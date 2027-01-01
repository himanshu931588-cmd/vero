"""Shared pooled async HTTP client for external requests with TCP/TLS keep-alive."""

from __future__ import annotations

import asyncio
import threading
from typing import Optional

import httpx

from app.config import settings

_LOCK = threading.Lock()
_CLIENT: Optional[httpx.AsyncClient] = None
_CLIENT_LOOP: Optional[asyncio.AbstractEventLoop] = None


def _build_client() -> httpx.AsyncClient:
    limits = httpx.Limits(
        max_connections=40,
        max_keepalive_connections=20,
        keepalive_expiry=30.0,
    )
    timeout = httpx.Timeout(settings.request_timeout, connect=5.0)
    return httpx.AsyncClient(
        limits=limits,
        timeout=timeout,
        follow_redirects=False,
    )


def get_http_client() -> httpx.AsyncClient:
    """Return a shared pooled AsyncClient bound to the current running event loop."""
    global _CLIENT, _CLIENT_LOOP
    try:
        current_loop = asyncio.get_running_loop()
    except RuntimeError:
        current_loop = None

    with _LOCK:
        if (
            _CLIENT is None
            or _CLIENT.is_closed
            or (_CLIENT_LOOP is not None and _CLIENT_LOOP is not current_loop)
            or (_CLIENT_LOOP is not None and _CLIENT_LOOP.is_closed())
        ):
            _CLIENT = _build_client()
            _CLIENT_LOOP = current_loop
        return _CLIENT


async def close_http_client() -> None:
    """Gracefully close the shared HTTP client pool."""
    global _CLIENT, _CLIENT_LOOP
    with _LOCK:
        client = _CLIENT
        _CLIENT = None
        _CLIENT_LOOP = None
    if client is not None and not client.is_closed:
        await client.aclose()
