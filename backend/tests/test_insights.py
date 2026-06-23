from app.metrics.insights import detect_peaks, week_start, weekly_volume


def _row(day, channel="x"):
    return {"published_at": f"{day}T00:00:00+00:00", "channel": channel, "sentiment": 0.0, "text": "", "author_handle": None, "reach": 0, "engagement": 0.0}


def test_week_start_is_monday():
    # 2026-05-06 is a Wednesday -> Monday 2026-05-04
    assert week_start("2026-05-06T12:00:00+00:00") == "2026-05-04"


def test_weekly_volume_buckets_by_iso_week():
    rows = [_row("2026-05-04"), _row("2026-05-06"), _row("2026-05-11")]
    assert weekly_volume(rows) == [
        {"week_start": "2026-05-04", "volume": 2},
        {"week_start": "2026-05-11", "volume": 1},
    ]


def test_detect_peaks_finds_spike_with_channel_and_pct():
    # baseline weeks of volume 1, one spike week of volume 10 driven by "news"
    rows = []
    for wk in ["2026-01-05", "2026-01-12", "2026-01-19", "2026-01-26", "2026-02-02"]:
        rows.append(_row(wk, channel="x"))
    rows += [_row("2026-02-09", channel="news") for _ in range(10)]
    rows.append(_row("2026-02-16", channel="x"))
    peaks = detect_peaks(rows, k=2.0, top_n=3)
    assert len(peaks) == 1
    p = peaks[0]
    assert p["label"] == "A"
    assert p["week_start"] == "2026-02-09"
    assert p["week_end"] == "2026-02-15"
    assert p["volume"] == 10
    assert p["top_channel"] == "news"
    assert p["pct_vs_baseline"] == 900  # (10-1)/1*100


def test_detect_peaks_empty_when_too_few_weeks():
    rows = [_row("2026-05-04"), _row("2026-05-11")]
    assert detect_peaks(rows) == []
