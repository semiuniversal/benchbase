from benchbase.responsiveness import build_responsiveness_profile


def test_responsiveness_eta_from_decode():
    speed = {"decode_tps": 100.0, "ttft_ms": 50.0, "prefill_tps": 1000.0}
    prof = build_responsiveness_profile(speed, prefill_raw_rows=[])
    assert prof["eta_completion_sec_512"] == 5.12
    assert prof["eta_provenance"] == "estimated"
    assert prof["measurement_provenance"]["decode"] == "measured"


def test_prefill_outlier_marks_estimated():
    speed = {"prefill_tps": 120_000.0}
    raw = [
        {
            "pp_throughput": {"values": [6000, 6500, 515000]},
            "est_ppt": {"values": [600, 620, 8]},
        }
    ]
    prof = build_responsiveness_profile(speed, prefill_raw_rows=raw)
    assert prof["prefill_provenance"] == "estimated"