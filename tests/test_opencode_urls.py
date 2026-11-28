from benchbase.creative.opencode_urls import (
    encode_opencode_server_route_key,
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