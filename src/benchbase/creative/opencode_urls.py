"""Split internal HttpApi bases from browser-facing OpenCode URLs."""

from __future__ import annotations

import base64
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


def encode_opencode_server_route_key(server_url: str) -> str:
    """Matches OpenCode web UI `sessionHref` (base64 of server connection URL)."""
    return base64.b64encode(server_url.strip().encode("utf-8")).decode("ascii")


def session_browser_href(session_id: str, *, browser_base: str) -> str:
    """
    Deep link for OpenCode ≥2.x web app (not legacy `/session/{id}`).
    See packages/app/src/utils/session-route.ts in upstream OpenCode.
    """
    sid = (session_id or "").strip()
    base = (browser_base or "").strip().rstrip("/")
    if not sid or not base:
        return base or ""
    key = encode_opencode_server_route_key(base)
    return f"{base}/server/{key}/session/{sid}"