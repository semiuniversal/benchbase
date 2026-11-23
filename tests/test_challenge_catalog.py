"""Creative challenge catalog discovery."""

from benchbase.creative.challenge_catalog import discover_challenges, get_challenge


def test_discover_includes_bundled_example():
    items = discover_challenges()
    assert any(c.id == "volcano-skunk-v1" for c in items)
    ex = get_challenge("volcano-skunk-v1")
    assert ex is not None
    assert ex.title == "Interactive canvas (bundled example)"
    assert ex.bundled is True
    assert len(ex.prompt_sha256) == 64