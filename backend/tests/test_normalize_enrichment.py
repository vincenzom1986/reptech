from app.ingest.normalize import coerce_value, FIELD_TYPES, normalize_dataframe
import polars as pl

def test_coerce_bool_variants():
    assert coerce_value("spam", "true") is True
    assert coerce_value("spam", "Yes") is True
    assert coerce_value("spam", "1") is True
    assert coerce_value("spam", "si") is True
    assert coerce_value("spam", "false") is False
    assert coerce_value("spam", "No") is False
    assert coerce_value("spam", "0") is False
    assert coerce_value("spam", "") is None
    assert coerce_value("spam", None) is None
    assert coerce_value("spam", "boh") is None

def test_new_fields_in_field_types():
    assert FIELD_TYPES["spam"] == "bool"
    assert FIELD_TYPES["influencer_score"] == "float"
    assert FIELD_TYPES["domain"] == "str"
    assert FIELD_TYPES["gender"] == "str"

def test_normalize_maps_new_fields():
    df = pl.DataFrame({"S": ["true"], "Inf": ["88.5"], "Dom": ["x.com"], "G": ["male"], "T": ["ciao"]})
    mapping = {"S": "spam", "Inf": "influencer_score", "Dom": "domain", "G": "gender", "T": "text"}
    rows = normalize_dataframe(df, mapping)
    assert rows[0]["spam"] is True
    assert rows[0]["influencer_score"] == 88.5
    assert rows[0]["domain"] == "x.com"
    assert rows[0]["gender"] == "male"
