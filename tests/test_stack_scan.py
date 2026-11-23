"""Host scan for Creative dependencies."""

from pathlib import Path

from benchbase.creative.playwright_check import discover_playwright_paths
from benchbase.creative.stack_scan import scan_creative_stack


def test_discover_chromium_under_cache(tmp_path, monkeypatch):
    chrome = tmp_path / "chromium-1" / "chrome-linux" / "chrome"
    chrome.parent.mkdir(parents=True)
    chrome.write_bytes(b"")
    chrome.chmod(0o755)
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path))
    out = discover_playwright_paths()
    assert out["creative_playwright_browsers_path"] == str(tmp_path.resolve())
    assert out["creative_playwright_executable"] == str(chrome.resolve())


def test_stack_scan_includes_findings(tmp_path, monkeypatch):
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path))
    report = scan_creative_stack()
    assert "findings" in report
    assert len(report["findings"]) >= 4
    assert "hostname" in report