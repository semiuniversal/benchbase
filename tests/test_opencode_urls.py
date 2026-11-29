from benchbase.creative.opencode_urls import (
    align_operator_opencode_origin,
    encode_opencode_server_route_key,
    pick_server_connection_url,
    resolve_opencode_session_link,
    session_browser_href,
)


def test_session_href_matches_opencode_2x():
    server = "https://example.com:4096"
    assert encode_opencode_server_route_key(server) == "aHR0cHM6Ly9leGFtcGxlLmNvbTo0MDk2"
    href = session_browser_href("session-1", browser_base=server)
    assert (
        href
        == "https://example.com:4096/server/aHR0cHM6Ly9leGFtcGxlLmNvbTo0MDk2/session/session-1"
    )


def test_tailscale_dns_maps_to_tailnet_ip_for_route_key_lookup():
    info_urls = [
        "http://127.0.0.1:49374",
        "http://100.88.17.92:49374",
        "http://192.168.4.139:49374",
    ]
    browser = "http://revenant.jackalope-bicolor.ts.net:49374"
    conn = pick_server_connection_url(info_urls=info_urls, browser_base=browser)
    assert conn == "http://100.88.17.92:49374"


def test_operator_origin_aligns_tailnet_ip_with_magic_dns_config():
    info_urls = ["http://100.88.17.92:49374"]
    from benchbase.config import Settings

    s = Settings(creative_opencode_web_public_url="http://revenant.example.ts.net:49374")
    bb, conn = align_operator_opencode_origin(settings=s, info_urls=info_urls)
    assert bb == "http://100.88.17.92:49374"
    assert conn == bb
    href = session_browser_href("ses_abc", browser_base=bb, server_connection_url=conn)
    key = encode_opencode_server_route_key(bb)
    assert href == f"{bb}/server/{key}/session/ses_abc"


def test_resolve_link_pairing():
    info_urls = ["http://100.88.17.92:49374"]
    from benchbase.config import Settings

    s = Settings(
        creative_opencode_web_public_url="http://revenant.example.ts.net:49374",
    )
    href, bb, conn = resolve_opencode_session_link("sid", settings=s, info_urls=info_urls)
    assert bb == "http://100.88.17.92:49374"
    assert conn == bb
    assert href is not None
    assert "/server/" in href and href.endswith("/session/sid")

def test_route_key_is_unpadded_base64url():
    # OpenCode rejects padded keys; this URL encodes with "==" in standard base64.
    key = encode_opencode_server_route_key("http://100.88.17.92:49374")
    assert key == "aHR0cDovLzEwMC44OC4xNy45Mjo0OTM3NA"
    assert "=" not in key and "+" not in key and "/" not in key
