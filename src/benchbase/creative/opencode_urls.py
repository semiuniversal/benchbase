"""Split internal HttpApi bases from browser-facing OpenCode URLs."""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

from benchbase.config import Settings, load_settings

_PRIVATE_HOSTS = frozenset({"localhost", "host.docker.internal"})


def _host_is_internal(host: str) -> bool:
    h = (host or "").strip().lower()
    if not h or h in _PRIVATE_HOSTS:
        return True
    if h.endswith(".ts.net"):
        return False
    try:
        addr = ipaddress.ip_address(h)
        return addr.is_private or addr.is_loopback or addr.is_link_local
    except ValueError:
        pass
    if re.match(r"^(br-|docker|veth)", h):
        return True
    return False


def pick_browser_opencode_base(
    *,
    settings: Settings | None = None,
    info_urls: list[str] | None = None,
) -> str | None:
    """URL operators open in a browser (Tailscale/LAN), never the container bridge API address."""
    s = settings or load_settings()
    if s.creative_opencode_web_public_url:
        return str(s.creative_opencode_web_public_url).rstrip("/")
    for raw in info_urls or []:
        try:
            host = urlparse(raw).hostname or ""
        except Exception:
            continue
        if host and not _host_is_internal(host):
            return raw.rstrip("/")
    return None


def internal_api_base(settings: Settings | None = None) -> str:
    s = settings or load_settings()
    return (s.creative_opencode_api_url or "http://host.docker.internal:49374").rstrip("/")