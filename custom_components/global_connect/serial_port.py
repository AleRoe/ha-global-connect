"""Helpers for exposing the GC232 as a Home Assistant serial port."""

from __future__ import annotations


def build_serial_bridge_url(host: str, port: int) -> str:
    """Return a serialx socket URL, including IPv6 bracket notation."""
    url_host = host
    if ":" in host and not host.startswith("["):
        url_host = f"[{host}]"
    return f"socket://{url_host}:{port}"
