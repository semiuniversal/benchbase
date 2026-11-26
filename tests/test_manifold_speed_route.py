from benchbase.manifold_speed_route import assess_route_card


def test_assess_ok_when_legacy_allow_present():
    """Route cards may still list legacy allow metadata; assessment ignores it."""
    route = {"name": "seat", "allow": ["min_tokens", "ignore_eos"], "clients": ["benchbase"]}
    out = assess_route_card(route, "seat")
    assert out["ok"] is True


def test_assess_ok_for_a_shared_route_without_allow():
    route = {"name": "seat", "allow": [], "clients": ["hermes", "openwebui", "benchbase"]}
    out = assess_route_card(route, "seat")
    assert out["ok"] is True


def test_assess_fail_route_missing():
    out = assess_route_card(None, "missing")
    assert out["ok"] is False
    assert out["reason"] == "route_not_listed"