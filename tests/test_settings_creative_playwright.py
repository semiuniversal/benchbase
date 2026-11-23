"""Creative Playwright settings fields."""

from benchbase.api.routes.settings import SettingsUpdate, merge_settings_update
from benchbase.config import Settings
from benchbase.creative.playwright_policy import playwright_policy_dict


def test_playwright_mode_normalizes():
    base = Settings()
    merged = merge_settings_update(
        base,
        SettingsUpdate(creative_playwright_mode="use_existing"),
    )
    assert merged.creative_playwright_mode == "use_existing"
    merged_bad = merge_settings_update(base, SettingsUpdate(creative_playwright_mode="kasm"))
    assert merged_bad.creative_playwright_mode == "off"


def test_playwright_policy_reflects_settings():
    s = Settings(
        creative_playwright_mode="use_existing",
        creative_playwright_executable="/usr/bin/chromium",
        creative_playwright_browsers_path="/opt/pw-browsers",
    )
    policy = playwright_policy_dict(s)
    assert policy["mode"] == "use_existing"
    assert policy["agent_browser"] is True
    assert policy["executable"] == "/usr/bin/chromium"