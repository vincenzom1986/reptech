"""Flatten/parse dei JSON Apify: dot-notation, unione chiavi, liste, NDJSON."""
import json

import pytest

from app.ingest.jsonsrc import flatten_json_records, parse_json_records


def test_flatten_dot_notation_and_key_union():
    records = [
        {"id": 1, "authorMeta": {"name": "u1", "fans": 10}, "searchQuery": "#x"},
        {"id": 2, "authorMeta": {"name": "u2", "fans": 20}, "input": "#y"},
    ]
    df = flatten_json_records(records)
    assert set(df.columns) >= {"id", "authorMeta.name", "authorMeta.fans", "searchQuery", "input"}
    rows = df.to_dicts()
    assert rows[0]["searchQuery"] == "#x" and rows[0]["input"] is None      # unione chiavi
    assert rows[1]["input"] == "#y" and rows[1]["searchQuery"] is None
    assert rows[1]["authorMeta.fans"] == "20"                               # stringificato


def test_flatten_lists():
    records = [{
        "mentions": ["@a", "@b"],
        "hashtags": [{"name": "adm"}, {"name": ""}, {"name": "dogane"}],
        "subtitleLinks": [{"language": "it", "downloadLink": "http://x"}],
    }]
    row = flatten_json_records(records).to_dicts()[0]
    assert row["mentions"] == "@a, @b"                    # lista di scalari
    assert row["hashtags"] == "adm, dogane"               # dict con name, vuoti saltati
    assert json.loads(row["subtitleLinks"]) == [{"language": "it", "downloadLink": "http://x"}]  # json.dumps


def test_flatten_scalars_stringified_none_kept():
    row = flatten_json_records([{"a": True, "b": 3.5, "c": None, "d": "x"}]).to_dicts()[0]
    assert row["a"] == "True" and row["b"] == "3.5" and row["c"] is None and row["d"] == "x"


def test_parse_array_and_ndjson():
    recs, warns = parse_json_records('[{"a": 1}, {"a": 2}]')
    assert len(recs) == 2 and warns == []
    recs, warns = parse_json_records('{"a": 1}\n\n{"a": 2}\n')
    assert len(recs) == 2 and warns == []


def test_parse_skips_non_dict_records_with_warning():
    recs, warns = parse_json_records('[{"a": 1}, 42, "x"]')
    assert len(recs) == 1 and len(warns) == 1


def test_parse_empty_or_invalid_raises():
    with pytest.raises(ValueError):
        parse_json_records("[]")
    with pytest.raises(ValueError):
        parse_json_records("not json at all")


def test_stage_one_detects_json(tmp_path):
    from app.ingest.extract import _stage_one
    ef = _stage_one("dataset.json", b'[{"a": 1}]', tmp_path)
    assert ef is not None and ef.file_format == "json"
    ef2 = _stage_one("data.csv", b'  [{"a": 1}]', tmp_path)   # contenuto json, estensione csv
    assert ef2 is not None and ef2.file_format == "json"
    ef3 = _stage_one("plain.csv", b"a,b\n1,2\n", tmp_path)    # csv vero -> invariato
    assert ef3 is not None and ef3.file_format == "csv"


def test_read_dataframe_json_roundtrip(tmp_path):
    from app.ingest.extract import _stage_one, read_dataframe
    payload = json.dumps([{"text": "ciao", "authorMeta": {"name": "u"}},
                          {"text": "mondo", "authorMeta": {"name": "v"}}]).encode()
    ef = _stage_one("d.json", payload, tmp_path)
    df = read_dataframe(ef)
    assert df.height == 2 and "authorMeta.name" in df.columns
