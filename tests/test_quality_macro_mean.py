from benchbase.scoring import _quality_macro_fields, RADAR_AXES


def _dim(primary: float | None, excluded=False):
    return {
        "primary": primary,
        "excluded_from_ranking": excluded,
    }


def test_macro_complete_six_axes():
    dims = {axis: _dim(80.0 + i) for i, axis in enumerate(RADAR_AXES)}
    out = _quality_macro_fields(dims)
    assert out["quality_macro_complete"] is True
    assert out["quality_macro_axes_used"] == 6
    assert out["quality_macro_mean"] is not None
    assert out["quality_macro_partial_mean"] is None


def test_macro_partial_when_axis_missing():
    dims = {axis: _dim(70.0) for axis in RADAR_AXES[:-1]}
    dims[RADAR_AXES[-1]] = _dim(None)
    out = _quality_macro_fields(dims)
    assert out["quality_macro_complete"] is False
    assert out["quality_macro_mean"] is None
    assert out["quality_macro_partial_mean"] == 70.0
    assert RADAR_AXES[-1] in (out["quality_macro_omitted_axes"] or [])