from datetime import datetime

import polars as pl

from app.ingest.normalize import coerce_value, normalize_dataframe


def test_coerce_sentiment_labels():
    assert coerce_value("sentiment", "Positive") == 1.0
    assert coerce_value("sentiment", "neg") == -1.0
    assert coerce_value("sentiment", "neutro") == 0.0
    assert coerce_value("sentiment", 0.4) == 0.4
    assert coerce_value("sentiment", "") is None


def test_coerce_int_and_float():
    assert coerce_value("likes", "10") == 10
    assert coerce_value("likes", None) is None
    assert coerce_value("engagement", "3.5") == 3.5


def test_coerce_datetime_parses_iso_and_common():
    assert coerce_value("published_at", "2026-05-01") == datetime(2026, 5, 1)
    assert coerce_value("published_at", "01/05/2026 14:30") == datetime(2026, 5, 1, 14, 30)
    assert coerce_value("published_at", "not a date") is None


def test_normalize_maps_columns_and_preserves_raw():
    df = pl.DataFrame(
        {
            "Author": ["@joe", "@ann"],
            "Message": ["love it", "hate it"],
            "Sentiment": ["positive", "negative"],
            "Likes": ["5", "0"],
            "Ignore me": ["x", "y"],
        }
    )
    mapping = {
        "Author": "author_handle",
        "Message": "text",
        "Sentiment": "sentiment",
        "Likes": "likes",
    }
    rows = normalize_dataframe(df, mapping)

    assert len(rows) == 2
    assert rows[0]["author_handle"] == "@joe"
    assert rows[0]["text"] == "love it"
    assert rows[0]["sentiment"] == 1.0
    assert rows[0]["likes"] == 5
    assert rows[1]["sentiment"] == -1.0
    # Unmapped source column is not promoted to a canonical field but is kept in raw.
    assert "Ignore me" not in rows[0]
    assert rows[0]["raw"]["Ignore me"] == "x"


def test_empty_value_does_not_overwrite_filled():
    # due colonne mappate allo stesso campo: quella vuota (dopo) non azzera la piena
    df = pl.DataFrame({"Full Text": ["testo pieno"], "Snippet": [""]})
    records = normalize_dataframe(df, {"Full Text": "text", "Snippet": "text"})
    assert records[0]["text"] == "testo pieno"


def test_filled_value_still_overwrites_filled_last_wins():
    # comportamento attuale pinnato: pieno-su-pieno vince l'ultima colonna
    df = pl.DataFrame({"A": ["primo"], "B": ["secondo"]})
    records = normalize_dataframe(df, {"A": "text", "B": "text"})
    assert records[0]["text"] == "secondo"
