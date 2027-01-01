"""URL validation, SSRF protection, image magic-byte checks, and safe HTTP fetching."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx

from app.config import settings
from app.services.http_client import get_http_client

ALLOWED_HTTP_PORTS = {None, 80, 443}


class UnsafeUrlError(ValueError):
    """Raised when a URL fails scheme, hostname, port, or SSRF checks."""


def _assert_ip_is_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    """Reject private, loopback, link-local, multicast, unspecified, and IPv4-mapped non-public IPs."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        _assert_ip_is_public(ip.ipv4_mapped)
        return
    if not ip.is_global or ip.is_multicast or ip.is_unspecified:
        raise UnsafeUrlError("Private, loopback, or reserved IP addresses are not allowed.")


def _parse_and_check_url_syntax(raw_url: str, *, allow_any_port: bool = False) -> tuple[str, str]:
    """Validate URL syntax synchronously and return (normalized_url, lower_hostname)."""
    url = raw_url.strip()
    if not url:
        raise UnsafeUrlError("URL cannot be empty.")

    if any(ch in url for ch in ("\r", "\n", "\x00")):
        raise UnsafeUrlError("URL contains invalid control characters.")

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise UnsafeUrlError("Only HTTP and HTTPS URLs are allowed.")

    if not allow_any_port:
        try:
            port = parsed.port
        except ValueError as exc:
            raise UnsafeUrlError("URL contains an invalid port number.") from exc
        if port not in ALLOWED_HTTP_PORTS:
            raise UnsafeUrlError(f"Port {port} is not allowed. Only standard HTTP(S) ports (80, 443) are permitted.")

    hostname = parsed.hostname
    if not hostname:
        raise UnsafeUrlError("URL is missing a valid hostname.")

    lower_host = hostname.lower().rstrip(".")
    if lower_host in {"localhost", "localhost.localdomain", "metadata.google.internal"} or lower_host.endswith(
        (".local", ".internal", ".localhost")
    ):
        raise UnsafeUrlError("Local or internal hostnames are not allowed.")

    if parsed.username or parsed.password:
        raise UnsafeUrlError("URLs containing embedded credentials are not allowed.")

    return url, lower_host


def normalize_and_validate_url(raw_url: str, *, allow_any_port: bool = False) -> str:
    """Validate URL syntax and ensure it targets a public HTTP(S) host."""
    url, lower_host = _parse_and_check_url_syntax(raw_url, allow_any_port=allow_any_port)
    _assert_public_host(lower_host)
    return url


async def async_normalize_and_validate_url(raw_url: str, *, allow_any_port: bool = False) -> str:
    """Validate URL syntax and resolve DNS in a worker thread to avoid blocking the event loop."""
    url, lower_host = _parse_and_check_url_syntax(raw_url, allow_any_port=allow_any_port)
    await asyncio.to_thread(_assert_public_host, lower_host)
    return url


def _assert_public_host(hostname: str) -> None:
    """Ensure the hostname does not resolve to a private, loopback, or reserved IP."""
    try:
        ip = ipaddress.ip_address(hostname)
        _assert_ip_is_public(ip)
        return
    except ValueError:
        pass

    try:
        addr_info = socket.getaddrinfo(hostname, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise UnsafeUrlError(f"Could not resolve hostname '{hostname}'.") from exc

    if not addr_info:
        raise UnsafeUrlError(f"Hostname '{hostname}' did not resolve to any address.")

    for entry in addr_info:
        ip_str = entry[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError as exc:
            raise UnsafeUrlError(f"Invalid resolved IP address: {ip_str}") from exc
        _assert_ip_is_public(ip)


def sniff_image_magic(data: bytes) -> str | None:
    """Inspect leading bytes to verify common raster image signatures."""
    if len(data) < 12:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"BM"):
        return "bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "tiff"
    if data[4:8] == b"ftyp" and data[8:12] in {b"avif", b"avis", b"heic", b"heix", b"mif1"}:
        return "heif"
    return None


async def safe_fetch_bytes(
    url: str,
    *,
    max_bytes: int,
    accept: str = "*/*",
    max_redirects: int = 4,
    timeout: float | None = None,
) -> tuple[bytes, str, str]:
    """Fetch a public URL safely with SSRF checks on every redirect and strict size limits.

    Returns (content_bytes, final_url, content_type).
    """
    current_url = await async_normalize_and_validate_url(url)
    headers = {
        "User-Agent": (
            f"Mozilla/5.0 (compatible; VeroFactCheckBot/{settings.app_version}; "
            "+https://github.com/himanshu931588-cmd/vero)"
        ),
        "Accept": accept,
        "Accept-Language": "en-IN,en;q=0.9",
    }

    req_timeout = httpx.Timeout(timeout or settings.request_timeout, connect=5.0)
    client = get_http_client()
    for _ in range(max_redirects + 1):
        async with client.stream("GET", current_url, headers=headers, timeout=req_timeout) as response:
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    raise httpx.HTTPError("Redirect response missing Location header.")
                next_url = urljoin(current_url, location)
                current_url = await async_normalize_and_validate_url(next_url)
                continue

            response.raise_for_status()

            content_length = response.headers.get("content-length")
            if content_length and content_length.isdigit() and int(content_length) > max_bytes:
                raise ValueError(
                    f"Remote content exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB)."
                )

            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError(
                        f"Remote content exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB)."
                    )
                chunks.append(chunk)

            content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
            return b"".join(chunks), str(response.url), content_type

    raise ValueError("Too many redirects while fetching the URL.")
