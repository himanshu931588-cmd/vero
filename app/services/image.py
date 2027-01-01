"""Image forensics (magic bytes, EXIF, C2PA scan, block-grid ELA, dHash, optional OCR)."""

from __future__ import annotations

import asyncio
import hashlib
import io
import shutil
import statistics
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

import httpx
from PIL import ExifTags, Image, ImageChops, ImageStat, UnidentifiedImageError

from app.config import settings
from app.schemas import ScoreFactor
from app.services.factcheck import (
    build_fact_check_links,
    evaluate_fact_check_matches,
    search_google_fact_check,
)
from app.services.scoring import build_credibility
from app.services.security import (
    UnsafeUrlError,
    normalize_and_validate_url,
    safe_fetch_bytes,
    sniff_image_magic,
)
from app.services.text_nlp import analyze_text_signals

# Guard against decompression bombs globally
Image.MAX_IMAGE_PIXELS = settings.max_image_pixels

EDITING_SOFTWARE_TOKENS = (
    "photoshop", "gimp", "canva", "pixlr", "lightroom", "snapseed", "picsart",
    "affinity", "paint.net", "midjourney", "dall-e", "dalle", "stable diffusion",
    "firefly", "ideogram", "flux", "comfyui", "automatic1111", "imagen",
)

AI_GENERATOR_TOKENS = (
    "midjourney", "dall-e", "dalle", "stable diffusion", "firefly", "ideogram",
    "flux", "comfyui", "automatic1111", "imagen", "ai generated", "synthid",
)

PROVENANCE_BYTE_MARKERS = (
    b"c2pa",
    b"jumb",
    b"caBX",
    b"synthid",
)


def is_tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def _compute_dhash(img: Image.Image, hash_size: int = 8) -> str:
    """Compute a perceptual difference hash (dHash) for duplicate/meme comparison."""
    resized = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    pixels = list(resized.get_flattened_data()) if hasattr(resized, "get_flattened_data") else list(resized.getdata())
    bits = []
    width = hash_size + 1
    for row in range(hash_size):
        offset = row * width
        for col in range(hash_size):
            bits.append(1 if pixels[offset + col] > pixels[offset + col + 1] else 0)
    value = 0
    for bit in bits:
        value = (value << 1) | bit
    return f"{value:0{hash_size * hash_size // 4}x}"


def _scan_raw_provenance_markers(raw_bytes: bytes) -> Dict[str, Any]:
    """Scan image binary header/tail for C2PA Content Credentials or AI provenance tags."""
    # Scan head (256 KB) and tail (128 KB) where JPEG/PNG metadata chunks usually live
    sample = (raw_bytes[:262144] + raw_bytes[-131072:]).lower() if len(raw_bytes) > 393216 else raw_bytes.lower()
    markers_found = [m.decode("ascii") for m in PROVENANCE_BYTE_MARKERS if m.lower() in sample]
    has_c2pa = any(m in {"c2pa", "jumb", "cabx"} for m in [x.lower() for x in markers_found])
    return {
        "has_c2pa_credentials": has_c2pa,
        "markers_found": sorted(set(markers_found)),
    }


def _extract_exif(img: Image.Image) -> Dict[str, Any]:
    """Extract safe, readable EXIF metadata tags and check for editing/AI software."""
    tags: Dict[str, str] = {}
    software_flags: List[str] = []
    ai_flags: List[str] = []

    try:
        exif = img.getexif()
    except Exception:
        exif = None

    if exif:
        for tag_id, value in exif.items():
            name = ExifTags.TAGS.get(tag_id, str(tag_id))
            if name in {"Make", "Model", "Software", "DateTime", "DateTimeOriginal", "Artist", "ImageDescription"}:
                text_val = str(value).strip()[:200]
                if text_val:
                    tags[name] = text_val

    # Also check PNG text chunks (where Stable Diffusion / ComfyUI / Photoshop store parameters)
    info_text_parts = [
        str(v)
        for k, v in (img.info or {}).items()
        if isinstance(v, (str, bytes))
        and k.lower() in {"software", "parameters", "prompt", "comment", "description", "author", "creator"}
    ]
    combined_meta = (" ".join(tags.values()) + " " + " ".join(info_text_parts)).lower()

    for token in EDITING_SOFTWARE_TOKENS:
        if token in combined_meta:
            software_flags.append(token)
    for token in AI_GENERATOR_TOKENS:
        if token in combined_meta:
            ai_flags.append(token)

    date_original = tags.get("DateTimeOriginal")
    date_modified = tags.get("DateTime")
    timestamp_modified = bool(date_original and date_modified and date_original != date_modified)

    return {
        "has_exif": bool(tags),
        "camera_make": tags.get("Make"),
        "camera_model": tags.get("Model"),
        "software": tags.get("Software"),
        "captured_at": date_original or date_modified,
        "modified_at": date_modified if timestamp_modified else None,
        "timestamp_modified": timestamp_modified,
        "tags_found": tags,
        "editing_software_detected": sorted(set(software_flags)),
        "ai_metadata_detected": sorted(set(ai_flags)),
    }


def _compute_ela(img: Image.Image, quality: int = 90) -> Dict[str, Any]:
    """Perform Error Level Analysis (ELA) with 8x8 block-grid hotspot variance."""
    rgb = img.convert("RGB")
    if max(rgb.size) > 1200:
        rgb.thumbnail((1200, 1200), Image.Resampling.LANCZOS)

    buffer = io.BytesIO()
    rgb.save(buffer, format="JPEG", quality=quality)
    buffer.seek(0)
    resaved = Image.open(buffer).convert("RGB")

    diff = ImageChops.difference(rgb, resaved)
    stat = ImageStat.Stat(diff)
    mean_error = round(sum(stat.mean) / 3.0, 2)
    stddev_error = round(sum(stat.stddev) / 3.0, 2)
    max_channel = max(extrema[1] for extrema in diff.getextrema())

    # 8x8 block-grid hotspot analysis catches localized splices/pasted text boxes
    w, h = diff.size
    block_means: List[float] = []
    grid = 8
    if w >= 64 and h >= 64:
        bw = w // grid
        bh = h // grid
        for gy in range(grid):
            for gx in range(grid):
                crop = diff.crop((gx * bw, gy * bh, (gx + 1) * bw, (gy + 1) * bh))
                c_stat = ImageStat.Stat(crop)
                block_means.append(sum(c_stat.mean) / 3.0)

    median_block = round(statistics.median(block_means), 2) if block_means else mean_error
    max_block = round(max(block_means), 2) if block_means else mean_error
    hotspot_ratio = round(max_block / max(median_block, 0.5), 2) if block_means else 1.0

    if stddev_error >= 9.0 or mean_error >= 8.5 or (hotspot_ratio >= 4.5 and max_block >= 8.0):
        risk = "Elevated"
        note = "Significant compression variance detected — image may contain spliced, overlaid, or heavily re-edited regions."
    elif stddev_error >= 4.5 or mean_error >= 4.0 or (hotspot_ratio >= 2.8 and max_block >= 4.5):
        risk = "Moderate"
        note = "Moderate compression difference — common in memes, social-media resaves, or lightly edited images."
    else:
        risk = "Low"
        note = "Uniform compression levels detected across the image."

    return {
        "mean_error": mean_error,
        "stddev_error": stddev_error,
        "max_diff": max_channel,
        "median_block_error": median_block,
        "max_block_error": max_block,
        "hotspot_ratio": hotspot_ratio,
        "risk_level": risk,
        "note": note,
        "caveat": "ELA is a heuristic signal, not definitive proof of manipulation. Screenshots and PNG graphics often show elevated values.",
    }


def _detect_screenshot_hint(width: int, height: int, img_format: str) -> bool:
    if width <= 0 or height <= 0:
        return False
    ratio = height / width
    is_tall_phone = 1.9 <= ratio <= 2.4 and 600 <= width <= 1440
    return is_tall_phone and img_format.upper() == "PNG"


def _run_ocr(img: Image.Image) -> Dict[str, Any]:
    """Run real Tesseract OCR if the binary is installed; otherwise report honestly."""
    if not is_tesseract_available():
        return {
            "available": False,
            "extracted_text": "",
            "word_count": 0,
            "engine": "Tesseract (not installed)",
            "note": (
                "OCR engine (Tesseract) is not installed on this server. "
                "Install Tesseract-OCR to enable automatic text extraction, "
                "or paste the image/meme text into the optional caption box below."
            ),
        }

    try:
        import pytesseract

        gray = img.convert("L")
        text = pytesseract.image_to_string(gray).strip()
        words = [w for w in text.split() if w]
        return {
            "available": True,
            "extracted_text": text[:3000],
            "word_count": len(words),
            "engine": "Tesseract OCR",
            "note": "Text extracted directly from uploaded image." if text else "No readable text detected in the image.",
        }
    except Exception as exc:
        return {
            "available": False,
            "extracted_text": "",
            "word_count": 0,
            "engine": "Tesseract OCR",
            "note": f"OCR failed: {exc}",
        }


def _process_image_sync(image_bytes: bytes) -> Dict[str, Any]:
    """Run CPU-bound Pillow inspection, ELA, provenance scan, and OCR in a worker thread."""
    if sniff_image_magic(image_bytes) is None:
        raise ValueError("File signature does not match a supported image format (JPG, PNG, GIF, WEBP, BMP, TIFF).")

    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            w, h = img.size
            if w * h > settings.max_image_pixels:
                raise ValueError(
                    f"Image resolution ({w}×{h}) exceeds maximum allowed pixel count."
                )
            img.load()
            img_format = img.format or "Unknown"
            width, height = img.size
            mode = img.mode
            dhash = _compute_dhash(img)
            exif_info = _extract_exif(img)
            ela_info = _compute_ela(img)
            ocr_info = _run_ocr(img)
            provenance = _scan_raw_provenance_markers(image_bytes)
            is_screenshot_like = _detect_screenshot_hint(width, height, img_format)
    except Image.DecompressionBombError as exc:
        raise ValueError("Image rejected due to unsafe pixel dimensions (decompression bomb protection).") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Uploaded file is not a valid or supported image.") from exc

    return {
        "img_format": img_format,
        "width": width,
        "height": height,
        "mode": mode,
        "dhash": dhash,
        "exif_info": exif_info,
        "ela_info": ela_info,
        "ocr_info": ocr_info,
        "provenance": provenance,
        "is_screenshot_like": is_screenshot_like,
    }


def _build_reverse_search_links(image_url: Optional[str]) -> List[Dict[str, str]]:
    links = [
        {"name": "Google Lens", "url": "https://lens.google.com/"},
        {"name": "TinEye Reverse Search", "url": "https://tineye.com/"},
        {"name": "Yandex Images", "url": "https://yandex.com/images/"},
    ]
    if image_url:
        encoded = quote_plus(image_url)
        links = [
            {"name": "Google Lens", "url": f"https://lens.google.com/uploadbyurl?url={encoded}"},
            {"name": "TinEye Reverse Search", "url": f"https://tineye.com/search?url={encoded}"},
            {"name": "Yandex Images", "url": f"https://yandex.com/images/search?rpt=imageview&url={encoded}"},
        ]
    return links


async def analyze_image_bytes(
    image_bytes: bytes,
    *,
    filename: str = "image",
    source_type: str = "File Upload",
    source_url: Optional[str] = None,
    caption: Optional[str] = None,
    similar_matches: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Run real forensic analysis, optional OCR, and caption claim checks on image bytes."""
    if not image_bytes:
        raise ValueError("Image data is empty.")
    if len(image_bytes) > settings.max_image_bytes:
        raise ValueError(
            f"Image exceeds maximum allowed size ({settings.max_image_bytes // (1024 * 1024)} MB)."
        )

    sha256_hash = hashlib.sha256(image_bytes).hexdigest()
    processed = await asyncio.to_thread(_process_image_sync, image_bytes)

    img_format = processed["img_format"]
    width = processed["width"]
    height = processed["height"]
    mode = processed["mode"]
    dhash = processed["dhash"]
    exif_info = processed["exif_info"]
    ela_info = processed["ela_info"]
    ocr_info = processed["ocr_info"]
    provenance = processed["provenance"]
    is_screenshot_like = processed["is_screenshot_like"]

    # Combine OCR text with any user-provided caption for NLP claim check
    combined_text = "\n".join(part.strip() for part in [ocr_info["extracted_text"], caption or ""] if part and part.strip())
    text_analysis = analyze_text_signals(combined_text) if combined_text else None

    factors: List[ScoreFactor] = []

    if exif_info["ai_metadata_detected"]:
        factors.append(
            ScoreFactor(
                name="AI-Generation Metadata",
                impact=-30,
                status="negative",
                description=f"Metadata mentions AI generation tool(s): {', '.join(exif_info['ai_metadata_detected'])}.",
            )
        )
    elif exif_info["editing_software_detected"]:
        factors.append(
            ScoreFactor(
                name="Editing Software Tag",
                impact=-14,
                status="warning",
                description=f"Metadata shows editing software: {', '.join(exif_info['editing_software_detected'])}.",
            )
        )
    elif exif_info["has_exif"] and exif_info["camera_make"]:
        factors.append(
            ScoreFactor(
                name="Camera EXIF Metadata",
                impact=12,
                status="positive",
                description=f"Contains original camera metadata ({exif_info['camera_make']} {exif_info['camera_model'] or ''}).".strip(),
            )
        )
    else:
        factors.append(
            ScoreFactor(
                name="Missing EXIF Metadata",
                impact=-4,
                status="neutral",
                description="No camera EXIF found (common on WhatsApp/social media images because platforms strip metadata).",
            )
        )

    if exif_info.get("timestamp_modified"):
        factors.append(
            ScoreFactor(
                name="EXIF Timestamp Mismatch",
                impact=-6,
                status="warning",
                description=f"Original capture date ({exif_info['captured_at']}) differs from modified date ({exif_info['modified_at']}).",
            )
        )

    if provenance["has_c2pa_credentials"]:
        factors.append(
            ScoreFactor(
                name="Content Credentials (C2PA)",
                impact=4,
                status="neutral",
                description="Contains C2PA/JUMBF provenance markers — inspect credentials to verify origin or AI disclosure.",
            )
        )

    if ela_info["risk_level"] == "Elevated":
        factors.append(
            ScoreFactor(
                name="Compression Anomaly (ELA)",
                impact=-16,
                status="warning",
                description=ela_info["note"],
            )
        )
    elif ela_info["risk_level"] == "Moderate":
        factors.append(
            ScoreFactor(
                name="Compression Variance (ELA)",
                impact=-6,
                status="neutral",
                description=ela_info["note"],
            )
        )
    else:
        factors.append(
            ScoreFactor(
                name="Compression Consistency (ELA)",
                impact=8,
                status="positive",
                description=ela_info["note"],
            )
        )

    if width < 300 or height < 300:
        factors.append(
            ScoreFactor(
                name="Low Resolution",
                impact=-6,
                status="warning",
                description=f"Small resolution ({width}×{height}px) makes tampering harder to verify and often indicates screenshots.",
            )
        )

    if similar_matches:
        top = similar_matches[0]
        factors.append(
            ScoreFactor(
                name="Previously Analyzed Image",
                impact=-6 if top["credibility_score"] < 50 else 0,
                status="warning" if top["credibility_score"] < 50 else "neutral",
                description=f"Matches record #{top['id']} ({top['match_type']}, distance {top['hamming_distance']}).",
            )
        )

    if text_analysis:
        if text_analysis["sensational_score"] >= 50:
            factors.append(
                ScoreFactor(
                    name="Caption / Overlay Text Risk",
                    impact=-16,
                    status="negative",
                    description="Text associated with the image uses sensational or clickbait language.",
                )
            )
        elif text_analysis["evidence_score"] >= 45:
            factors.append(
                ScoreFactor(
                    name="Caption Attribution",
                    impact=8,
                    status="positive",
                    description="Caption includes attribution or source references.",
                )
            )

    query_text = combined_text[:120] if combined_text else filename
    fc_links = build_fact_check_links(query_text, prioritize_indian=True)
    fc_matches = await search_google_fact_check(query_text) if combined_text else []
    fc_factor = evaluate_fact_check_matches(fc_matches)
    if fc_factor:
        factors.append(fc_factor)

    credibility = build_credibility(60, factors)

    recommendations = [
        "Use the reverse image search links below (Google Lens, TinEye, Yandex) to see where and when this image first appeared online.",
        "Watch for out-of-context photos — old event images are often reused with new captions.",
    ]
    if is_screenshot_like:
        recommendations.append("Dimensions match a mobile screenshot — verify the original source app or website directly.")
    if not ocr_info["available"]:
        recommendations.append("Tip: Enter text visible on the meme/screenshot into the optional caption field to run claim analysis on it.")

    educational_tips = [
        "WhatsApp and Instagram automatically strip EXIF metadata and recompress images, so missing EXIF alone doesn't prove a fake.",
        "Check shadows, hands, text spelling, and background edges when spotting AI-generated visuals.",
    ]

    preview = f"{filename} ({img_format}, {width}×{height}px, {len(image_bytes) / 1024:.1f} KB)"

    return {
        "analysis_type": "image",
        "title": f"Image Analysis: {filename[:70]}",
        "input_preview": preview,
        "credibility": credibility.model_dump(),
        "details": {
            "source_type": source_type,
            "source_url": source_url,
            "file_info": {
                "filename": filename,
                "format": img_format,
                "dimensions": f"{width} × {height}",
                "width": width,
                "height": height,
                "mode": mode,
                "size_kb": round(len(image_bytes) / 1024, 1),
                "sha256": sha256_hash,
                "perceptual_dhash": dhash,
                "screenshot_like": is_screenshot_like,
            },
            "exif_metadata": exif_info,
            "provenance": provenance,
            "ela_forensics": ela_info,
            "ocr": ocr_info,
            "similar_matches": similar_matches or [],
            "caption_analysis": (
                {
                    "text": combined_text[:500],
                    "topics": text_analysis["topics"],
                    "claims": text_analysis["claims"],
                    "sensational_score": text_analysis["sensational_score"],
                    "bias_label": text_analysis["bias_label"],
                }
                if text_analysis
                else None
            ),
            "reverse_search_links": _build_reverse_search_links(source_url),
        },
        "recommendations": recommendations,
        "educational_tips": educational_tips,
        "fact_check_links": [link.model_dump() for link in fc_links],
        "fact_check_matches": [m.model_dump() for m in fc_matches],
        "data_mode": "live_forensics_with_ocr" if ocr_info["available"] else "live_forensics",
    }


async def analyze_image_url(
    raw_url: str,
    caption: Optional[str] = None,
    similar_lookup: Any = None,
) -> Dict[str, Any]:
    """Safely download a public image URL (supports CDN URLs with query params) and analyze it."""
    validated_url = await asyncio.to_thread(normalize_and_validate_url, raw_url)
    try:
        raw_bytes, final_url, content_type = await safe_fetch_bytes(
            validated_url,
            max_bytes=settings.max_image_bytes,
            accept="image/*,*/*;q=0.5",
        )
    except UnsafeUrlError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise ValueError(f"Could not download image from URL: {exc}") from exc

    if content_type and not (content_type.startswith("image/") or content_type == "application/octet-stream"):
        raise ValueError(f"URL did not return an image (received '{content_type}').")

    filename = final_url.rstrip("/").split("/")[-1].split("?")[0] or "remote-image"
    return await analyze_image_bytes(
        raw_bytes,
        filename=filename[:100],
        source_type="Image URL",
        source_url=final_url,
        caption=caption,
    )
