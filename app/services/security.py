"""URL validation, SSRF protection, and safe HTTP fetching."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx

from app.config import settings


class UnsafeUrlError(ValueError):
    """Raised when a URL fails scheme, hostname, or SSRF checks."""


def normalize_and_validate_url(raw_url: str) -> str:
    """Validate URL syntax and ensure it targets a public HTTP(S) host."""
    url = raw_url.strip()
    if not url:
        raise UnsafeUrlError("URL cannot be empty.")

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise UnsafeUrlError("Only HTTP and HTTPS URLs are allowed.")

    hostname = parsed.hostname
    if not hostname:
        raise UnsafeUrlError("URL is missing a valid hostname.")

    lower_host = hostname.lower()
    if lower_host in {"localhost", "localhost.localdomain"} or lower_host.endswith(".local"):
        raise UnsafeUrlError("Local or internal hostnames are not allowed.")

    if parsed.username or parsed.password:
        raise UnsafeUrlError("URLs containing embedded credentials are not allowed.")

    _assert_public_host(hostname)
    return url


def _assert_public_host(hostname: str) -> None:
    """Ensure the hostname does not resolve to a private, loopback, or reserved IP."""
    try:
        ip = ipaddress.ip_address(hostname)
        if not ip.is_global:
            raise UnsafeUrlError("Private, loopback, or reserved IP addresses are not allowed.")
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
        if not ip.is_global:
            raise UnsafeUrlError("Target host resolves to a non-public IP address.")


async def safe_fetch_bytes(
    url: str,
    *,
    max_bytes: int,
    accept: str = "*/*",
    max_redirects: int = 4,
    timeout: float | None = None,
) -> tuple[bytes, str, str]:
    """Fetch a public URL safely with SSRF checks on redirects and size limits.

    Returns (content_bytes, final_url, content_type).
    """
    current_url = normalize_and_validate_url(url)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (compatible; VeroFactCheckBot/2.0; "
            "+https://github.com/himanshu931588-cmd/vero)"
        ),
        "Accept": accept,
        "Accept-Language": "en-IN,en;q=0.9",
    }

    req_timeout = timeout or settings.request_timeout
    async with httpx.AsyncClient(timeout=req_timeout, follow_redirects=False) as client:
        for _ in range(max_redirects + 1):
            async with client.stream("GET", current_url, headers=headers) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise httpx.HTTPError("Redirect response missing Location header.")
                    next_url = urljoin(current_url, location)
                    current_url = normalize_and_validate_url(next_url)
                    continue

                response.raise_for_status()

                content_length = response.headers.get("content-length")
                if content_length and content_length.isdigit() and int(content_length) > max_bytes:
                    raise ValueError(
                        f"Remote content exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB)."
                    )

                chunks = []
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
