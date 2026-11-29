"""Split internal HttpApi bases from browser-facing OpenCode URLs."""

from __future__ import annotations

import base64
import ipaddress
import re
from urllib.parse import urlparse

from benchbase.config import Settings, load_settings

_PRIVATE_HOSTS = frozenset({"localhost", "host.docker.internal"})
_TAILNET_V4 = ipaddress.ip_network("100.64.0.0/10")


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


def _norm_url(url: str) -> str:
    return (url or "").strip().rstrip("/")


def _url_port(url: str) -> int:
    p = urlparse(url)
    return p.port if p.port is not None else (443 if p.scheme == "https" else 80)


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


def pick_server_connection_url(
    *,
    info_urls: list[str] | None,
    browser_base: str | None,
) -> str | None:
    """
    ServerConnection route key must match a URL OpenCode advertises in GET /api/info.

    Operators may configure MagicDNS (revenant.foo.ts.net) while /api/info lists the Tailscale
    IPv4 (100.x.x.x). Use :func:`align_operator_opencode_origin` so session links and the SPA share one
    origin (operator browser auth is independent of BenchBase).
    """
    urls = [_norm_url(u) for u in (info_urls or []) if u and u.strip()]
    origin = _norm_url(browser_base) if browser_base else ""
    if not urls:
        return origin or None
    if origin and origin in urls:
        return origin
    if not origin:
        return _best_reachable_url(urls)

    op = urlparse(origin)
    port = _url_port(origin)
    same_port = [u for u in urls if _url_port(u) == port]
    if not same_port:
        same_port = urls

    host = (op.hostname or "").lower()
    if host:
        for u in same_port:
            if (urlparse(u).hostname or "").lower() == host:
                return u

    if host.endswith(".ts.net"):
        for u in same_port:
            try:
                addr = ipaddress.ip_address(urlparse(u).hostname or "")
            except ValueError:
                continue
            if addr in _TAILNET_V4:
                return u

    return _best_reachable_url(same_port) or _best_reachable_url(urls) or origin


def align_operator_opencode_origin(
    *,
    settings: Settings | None = None,
    info_urls: list[str] | None = None,
) -> tuple[str | None, str | None]:
    """
    Return (browser_base, server_connection_url) using a **single HTTP origin** when the
    configured public URL is MagicDNS but OpenCode only advertises the tailnet IP.

    Otherwise the SPA loads on ``*.ts.net`` while API calls go to ``100.x`` — the browser has
    no stored HttpApi Basic credentials on the API origin and shows the native login sheet.
    """
    s = settings or load_settings()
    configured = pick_browser_opencode_base(settings=s, info_urls=info_urls)
    if not configured:
        return None, None
    conn = pick_server_connection_url(info_urls=info_urls, browser_base=configured)
    if not conn:
        return configured, configured
    if _norm_url(configured) == _norm_url(conn):
        return configured, conn
    host = (urlparse(configured).hostname or "").lower()
    conn_host = urlparse(conn).hostname or ""
    if host.endswith(".ts.net"):
        try:
            if ipaddress.ip_address(conn_host) in _TAILNET_V4:
                return conn, conn
        except ValueError:
            pass
    return configured, conn


def _best_reachable_url(urls: list[str]) -> str | None:
    """Prefer site LAN over docker bridge gateways."""
    for u in urls:
        h = urlparse(u).hostname or ""
        if h.startswith("192.168.") and not h.endswith(".0.1"):
            return u
    for u in urls:
        h = urlparse(u).hostname or ""
        try:
            addr = ipaddress.ip_address(h)
        except ValueError:
            continue
        if addr in _TAILNET_V4:
            return u
    for u in urls:
        h = urlparse(u).hostname or ""
        if h == "127.0.0.1":
            return u
    return urls[0] if urls else None


def internal_api_base(settings: Settings | None = None) -> str:
    s = settings or load_settings()
    return (s.creative_opencode_api_url or "http://host.docker.internal:49374").rstrip("/")


def encode_opencode_server_route_key(server_url: str) -> str:
    """Matches OpenCode web UI route keys: URL-safe base64 with ``=`` padding stripped.

    OpenCode re-encodes the decoded key and rejects the route unless it matches exactly,
    so padded standard base64 crashes the SPA (``reading 'type'``).
    """
    raw = base64.urlsafe_b64encode(server_url.strip().encode("utf-8")).decode("ascii")
    return raw.rstrip("=")


def session_browser_href(
    session_id: str,
    *,
    browser_base: str,
    server_connection_url: str | None = None,
) -> str:
    """
    Deep link for OpenCode ≥2.x web app (not legacy `/session/{id}`).

    ``browser_base`` is where the operator loads the SPA; ``server_connection_url`` is the
    registered OpenCode server key (usually from /api/info urls).
    """
    sid = (session_id or "").strip()
    base = _norm_url(browser_base)
    if not sid or not base:
        return base
    conn = _norm_url(server_connection_url) if server_connection_url else base
    key = encode_opencode_server_route_key(conn)
    return f"{base}/server/{key}/session/{sid}"


def resolve_opencode_session_link(
    session_id: str,
    *,
    settings: Settings | None = None,
    info_urls: list[str] | None = None,
) -> tuple[str | None, str | None, str | None]:
    """Return (deep_link, browser_base, server_connection_url)."""
    browser_base, conn = align_operator_opencode_origin(settings=settings, info_urls=info_urls)
    if not browser_base or not session_id:
        return None, browser_base, None
    if not conn:
        return None, browser_base, None
    href = session_browser_href(
        session_id,
        browser_base=browser_base,
        server_connection_url=conn,
    )
    return href, browser_base, conn