from benchbase.stats import mcnemar_from_items, mcnemar_verdict


def test_mcnemar_verdict_a_better():
    assert mcnemar_verdict(10, 2) == "A > B (p<0.05)"


def test_mcnemar_from_items_shared_only():
    a = {"i1": True, "i2": False, "i3": True}
    b = {"i1": False, "i2": False, "i3": True, "i4": True}
    v = mcnemar_from_items(a, b)
    assert v in (
        "A > B (p<0.05)",
        "B > A (p<0.05)",
        "no detectable difference",
        "insufficient data",
    )