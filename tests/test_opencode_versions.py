"""OpenCode version policy from npm."""

from unittest.mock import patch

from benchbase.creative.opencode_versions import (
    classify_installed_version,
    opencode_version_policy,
)


def test_policy_uses_npm_latest():
    with patch(
        "benchbase.creative.opencode_versions.fetch_npm_latest_version",
        return_value="1.19.6",
    ):
        p = opencode_version_policy()
    assert p["latest_version"] == "1.19.6"
    assert p["install_target"] == "1.19.6"


def test_classify_warns_below_minimum():
    with patch(
        "benchbase.creative.opencode_versions.fetch_npm_latest_version",
        return_value="1.19.6",
    ):
        c = classify_installed_version("1.0.79")
    assert c["meets_minimum"] is False
    c2 = classify_installed_version("1.19.6")
    assert c2["matches_latest"] is True