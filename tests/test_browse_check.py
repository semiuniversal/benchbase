"""OpenCode Browse extension checks."""

from unittest.mock import patch

from benchbase.config import Settings
from benchbase.creative.browse_check import mcp_browse_status, run_browse_presence_check
from benchbase.creative.environment_check import run_creative_environment_check


def test_mcp_browse_connected():
    with patch(
        "benchbase.creative.browse_check.list_mcp",
        return_value={"data": [{"name": "browse", "status": {"status": "connected"}}]},
    ):
        st, detail = mcp_browse_status()
    assert st == "pass"
    assert "connected" in detail


def test_environment_not_scored_ready_without_browse():
    s = Settings(
        creative_arena_enabled=True,
        creative_opencode_mode="use_existing",
        creative_browser_integration="opencode_extension",
        creative_opencode_auth="basic",
        creative_opencode_service_json="/app/x",
    )
    with (
        patch("benchbase.creative.environment_check.check_api_reachable", return_value=(True, "2.4.1")),
        patch("benchbase.creative.environment_check.host_data_root", return_value=(True, "/data")),
        patch(
            "benchbase.creative.environment_check.creative_workspace_ready",
            return_value=(True, "/lab → /app/creative_workspaces"),
        ),
        patch("benchbase.creative.environment_check.service_json_ready", return_value=(True, "ok")),
        patch(
            "benchbase.creative.environment_check.mcp_browse_status",
            return_value=("fail", "No browse MCP"),
        ),
    ):
        out = run_creative_environment_check(s)
    assert out["opencode_qualified"] is True
    assert out["browser_qualified"] is False
    assert out["creative_scored_ready"] is False