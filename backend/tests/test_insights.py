from app.metrics.insights import detect_peaks, week_start, weekly_volume, sentiment_over_time, enriched_top_authors, word_cloud, weekly_interactions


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


def test_sentiment_over_time_weekly_counts():
    rows = [
        {"published_at": "2026-05-04T00:00:00+00:00", "sentiment": 1.0},
        {"published_at": "2026-05-05T00:00:00+00:00", "sentiment": -1.0},
        {"published_at": "2026-05-06T00:00:00+00:00", "sentiment": 0.0},
        {"published_at": "2026-05-11T00:00:00+00:00", "sentiment": None},
        {"published_at": "2026-05-12T00:00:00+00:00", "sentiment": 0.9},
    ]
    assert sentiment_over_time(rows) == [
        {"week_start": "2026-05-04", "positive": 1, "negative": 1, "neutral": 1},
        {"week_start": "2026-05-11", "positive": 1, "negative": 0, "neutral": 0},
    ]


def test_enriched_top_authors_breakdown_and_order():
    rows = [
        {"author_handle": "@a", "channel": "instagram", "sentiment": -1.0, "reach": 100, "engagement": 4.0},
        {"author_handle": "@a", "channel": "instagram", "sentiment": -1.0, "reach": 50, "engagement": 2.0},
        {"author_handle": "@a", "channel": "x", "sentiment": 1.0, "reach": 0, "engagement": 0.0},
        {"author_handle": "@b", "channel": "x", "sentiment": -1.0, "reach": 10, "engagement": 1.0},
        {"author_handle": None, "channel": "x", "sentiment": 0.0, "reach": 5, "engagement": 0.0},
    ]
    out = enriched_top_authors(rows, top_n=10)
    assert out[0] == {
        "author_handle": "@a", "channel": "instagram", "mentions": 3,
        "pos": 1, "neg": 2, "neu": 0, "reach_avg": 50, "interactions_avg": 2.0,
    }
    assert out[1]["author_handle"] == "@b"
    assert len(out) == 2  # None handle escluso


def test_word_cloud_filters_stopwords_and_colors_by_sentiment():
    rows = [
        {"text": "Amo questo prodotto, prodotto super! https://x.co @tizio #beauty", "sentiment": 1.0},
        {"text": "Prodotto pessimo e lento", "sentiment": -1.0},
        {"text": "the and con di un", "sentiment": 0.0},  # solo stopword IT/EN
    ]
    out = word_cloud(rows, top_n=10)
    terms = {t["term"]: t for t in out}
    assert "prodotto" in terms
    assert terms["prodotto"]["count"] == 3
    # prodotto compare in una mention pos (sent 1.0) e una neg (-1.0) -> media 0.0 -> neutral
    assert terms["prodotto"]["sentiment"] == "neutral"
    # stopword e url/mention rimossi
    assert "the" not in terms and "and" not in terms and "con" not in terms
    assert "https" not in terms and "tizio" not in terms
    # hashtag: la parola resta senza '#'
    assert "beauty" in terms


def test_word_cloud_includes_emoji():
    rows = [{"text": "bellissimo 😍😍 prodotto", "sentiment": 1.0}]
    out = word_cloud(rows, top_n=10)
    terms = {t["term"]: t["count"] for t in out}
    assert terms.get("😍") == 2


from app.metrics.insights import previous_window


def test_previous_window_equal_duration_immediately_before():
    assert previous_window("2026-05-01", "2026-05-10") == ("2026-04-21", "2026-04-30")
    assert previous_window("2026-05-01T12:00:00+00:00", "2026-05-01T23:00:00+00:00") == ("2026-04-30", "2026-04-30")


def _irow(day, likes=0, comments=0, shares=0):
    return {"published_at": f"{day}T00:00:00+00:00", "likes": likes, "comments": comments,
            "shares": shares, "engagement": None, "text": "", "channel": "x"}


def test_weekly_interactions_sums_hybrid_per_week():
    rows = [
        _irow("2026-05-04", likes=3, comments=1),   # settimana 05-04 → 4
        _irow("2026-05-06", shares=2),              # settimana 05-04 → 2
        _irow("2026-05-11", likes=10),              # settimana 05-11 → 10
        {"published_at": None, "likes": 999},       # senza published_at → escluso
    ]
    assert weekly_interactions(rows) == [
        {"week_start": "2026-05-04", "interactions": 6},
        {"week_start": "2026-05-11", "interactions": 10},
    ]
