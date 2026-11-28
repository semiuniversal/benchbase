"""Creative environment validation."""

from unittest.mock import patch

from benchbase.config import Settings
from benchbase.creative.deployment import http_only_deployment
from benchbase.creative.environment_check import run_creative_environment_check


def test_http_only_deployment_from_env(monkeypatch):
    monkeypatch.setenv("BENCHBASE_OPENCODE_HTTP_ONLY", "1")
    s = Settings(creative_opencode_auth="basic", creative_opencode_service_json="/app/secrets/x")
    assert http_only_deployment(s)


def test_environment_check_fast_fail(monkeypatch, tmp_path):
    monkeypatch.setenv("BENCHBASE_HOST_DATA", str(tmp_path))
    monkeypatch.setenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", str(tmp_path / "creative_ws"))
    (tmp_path / "creative_ws").mkdir()
    monkeypatch.setenv("BENCHBASE_OPENCODE_HTTP_ONLY", "1")
    svc = tmp_path / "service.json"
    svc.write_text('{"password":"x"}', encoding="utf-8")
    s = Settings(
        creative_arena_enabled=True,
        creative_opencode_mode="use_existing",
        creative_opencode_auth="basic",
        creative_opencode_service_json=str(svc),
    )
    with patch(
        "benchbase.creative.opencode_http.check_api_reachable",
        return_value=(False, "timed out"),
    ):
        started = __import__("time").time()
        out = run_creative_environment_check(s)
        elapsed = __import__("time").time() - started
    assert elapsed < 8
    assert out["opencode_qualified"] is False
    assert any(st["id"] == "http_api" and st["status"] == "fail" for st in out["steps"])


def test_environment_check_browser_url_branch_with_public_url(monkeypatch, tmp_path):
    """Regression: browser URL step must not crash (invalid walrus syntax broke the whole check)."""
    monkeypatch.setenv("BENCHBASE_HOST_DATA", str(tmp_path))
    monkeypatch.setenv("BENCHBASE_CREATIVE_WORKSPACE_DIR", str(tmp_path / "creative_ws"))
    (tmp_path / "creative_ws").mkdir()
    monkeypatch.setenv("BENCHBASE_OPENCODE_HTTP_ONLY", "1")
    monkeypatch.setenv(
        "BENCHBASE_OPENCODE_WEB_PUBLIC_URL",
        "http://revenant.example.ts.net:49374",
    )
    svc = tmp_path / "service.json"
    svc.write_text('{"password":"x"}', encoding="utf-8")
    s = Settings(
        creative_arena_enabled=True,
        creative_opencode_mode="use_existing",
        creative_opencode_auth="basic",
        creative_opencode_service_json=str(svc),
        creative_opencode_web_public_url="http://revenant.example.ts.net:49374",
    )
    info = {
        "urls": [
            "http://127.0.0.1:49374",
            "http://100.88.17.92:49374",
        ],
    }
    with (
        patch("benchbase.creative.opencode_http.check_api_reachable", return_value=(True, "2.4.1")),
        patch("benchbase.creative.opencode_http.get_info", return_value=info),
        patch("benchbase.creative.environment_check.host_data_root", return_value=(True, "/data")),
        patch(
            "benchbase.creative.environment_check.creative_workspace_ready",
            return_value=(True, "ok"),
        ),
        patch("benchbase.creative.environment_check.service_json_ready", return_value=(True, "ok")),
        patch(
            "benchbase.creative.environment_check.mcp_browse_status",
            return_value=("pass", "browse ok"),
        ),
    ):
        out = run_creative_environment_check(s)
    assert out["opencode_qualified"] is True
    browser = next(st for st in out["steps"] if st["id"] == "browser_opencode_url")
    assert browser["status"] == "pass"
    assert "one origin" in browser["detail"] or "revenant.example" in browser["detail"]