"""Creative browser integration policy."""

from benchbase.api.routes.settings import SettingsUpdate, merge_settings_update
from benchbase.config import Settings
from benchbase.creative.browser_policy import normalize_browser_integration, browser_policy_dict


def test_normalize_browser_integration_defaults():
    assert normalize_browser_integration(None) == "opencode_extension"
    assert normalize_browser_integration("kasm_playwright") == "kasm_playwright"


def test_merge_settings_browser_fields():
    merged = merge_settings_update(
        Settings(),
        SettingsUpdate(
            creative_browser_integration="kasm_playwright",
            creative_kasm_cdp_endpoint="http://10.0.0.1:9223",
            creative_workspace_host_root="/srv/benchbase/data",
        ),
    )
    assert merged.creative_browser_integration == "kasm_playwright"
    assert merged.creative_workspace_host_root == "/srv/benchbase/data"


def test_browser_policy_kasm_skill_name():
    s = Settings(
        creative_browser_integration="kasm_playwright",
        creative_kasm_cdp_endpoint="http://192.168.4.150:9223",
    )
    pol = browser_policy_dict(s)
    assert pol["primary_skill"] == "kasm-playwright"
    assert pol["requires_kasm_mcp"] is True