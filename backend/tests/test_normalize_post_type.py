import polars as pl

from app.ingest.normalize import normalize_dataframe


def test_normalize_sets_post_type_from_source_row():
    df = pl.DataFrame({"Message": ["ciao"], "MessageType": ["X Reply"], "Canale": ["TWITTER"]})
    mapping = {"Message": "text", "Canale": "channel"}
    records = normalize_dataframe(df, mapping)
    assert records[0]["post_type"] == "reply"
    assert records[0]["text"] == "ciao"


def test_normalize_post_type_unknown_without_signal():
    df = pl.DataFrame({"Message": ["ciao"], "Canale": ["TWITTER"]})
    records = normalize_dataframe(df, {"Message": "text", "Canale": "channel"})
    assert records[0]["post_type"] == "unknown"
