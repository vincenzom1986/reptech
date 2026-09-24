import csv
import json

import pytest

from reptech_ml.corpus import build_corpus, read_jsonl, stratified_sample, write_jsonl
from reptech_ml.dictionaries import Entity

SALT = b"test-salt"


def _ent(eid, name, accounts=None):
    return Entity(id=eid, name=name, vat=None, abi=None, accounts=accounts or {},
                  keywords=(), category=None, stats={})


ENTS = [_ent("xyz", "Banca XYZ", {"x": ("bancaxyz",)}), _ent("abc", "Banca ABC"),
        _ent("e3", "Banca Tre"), _ent("e4", "Banca Quattro"), _ent("e5", "Banca Cinque")]


def _write_export(path, rows):
    from app.exports.csv import _HEADER  # stesso formato di GET /projects/{id}/export.csv
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=_HEADER, extrasaction="ignore")
        w.writeheader()
        for i, r in enumerate(rows, 1):
            w.writerow({"id": i, **{k: ("" if v is None else v) for k, v in r.items()}})
    return path


ROWS = [
    {"text": "@bancaxyz mi avete bloccato il conto, vergogna", "channel": "Twitter",
     "author_handle": "Mario_Rossi", "sentiment": -0.8, "published_at": "2026-01-02 10:00:00"},
    {"text": "Banca ABC app lenta oggi", "channel": "Facebook", "author_handle": "anna",
     "sentiment": -0.2},
    {"text": "ok", "channel": "Twitter"},                                         # troppo corto? no: 2 car. < 3
    {"text": "", "channel": "Twitter"},                                           # vuoto
    {"text": "Banca XYZ offerta imperdibile", "channel": "Twitter", "spam": True},  # spam
    {"text": "@BancaXYZ mi avete bloccato il conto,   VERGOGNA", "channel": "Twitter",
     "author_handle": "altro"},                                                    # near-dup della riga 1
    {"text": "Apro il conto con Banca ABC #adv #sponsorizzato", "channel": "Instagram"},  # sponsorship
    {"text": "Borsa: Banca XYZ +2%, Banca ABC -1%", "channel": "News"},           # quotazioni
    {"text": "Rassegna: Banca XYZ, Banca ABC, Banca Tre, Banca Quattro, Banca Cinque",
     "channel": "News"},                                                           # >4 enti
    {"text": "Bel tempo oggi a Roma", "channel": "Twitter"},                      # nessun ente
    {"text": "L'inchiesta su Banca XYZ e i mutui venduti ai pensionati", "channel": "News",
     "sentiment": 0.1, "language": "it"},
]


@pytest.fixture
def export(tmp_path):
    return _write_export(tmp_path / "export.csv", ROWS)


def test_exclusions_are_counted(export):
    recs, stats = build_corpus([export], ENTS, salt=SALT)
    assert stats == {"read": 11, "empty_or_short": 2, "spam": 1, "duplicate": 1, "sponsorship": 1,
                     "news_roundup": 2, "no_entity": 1, "kept": 3}
    assert [r.text for r in recs] == [ROWS[0]["text"], ROWS[1]["text"], ROWS[10]["text"]]


def test_target_mask_and_source_type(export):
    recs, _ = build_corpus([export], ENTS, salt=SALT)
    r0, r1, r2 = recs
    assert (r0.target_entity, r0.mention_kind, r0.source_type) == ("xyz", "explicit", "post")
    assert r0.text_masked == "@[ENTE_TARGET] mi avete bloccato il conto, vergogna"
    assert (r1.target_entity, r1.mention_kind) == ("abc", "implicit")
    assert (r2.source_type, r2.lang, r2.tool_sentiment) == ("news", "it", 0.1)


def test_authors_are_pseudonymised(export, tmp_path):
    recs, _ = build_corpus([export], ENTS, salt=SALT)
    out = tmp_path / "c.jsonl"
    write_jsonl(recs, out)
    raw = out.read_text(encoding="utf-8")
    assert "mario_rossi" not in raw.lower() and "anna" not in raw
    again, _ = build_corpus([export], ENTS, salt=SALT)
    other, _ = build_corpus([export], ENTS, salt=b"altro")
    assert recs[0].author_pseudo == again[0].author_pseudo != other[0].author_pseudo
    assert recs[2].author_pseudo is None
    assert [r.uid for r in read_jsonl(out)] == [r.uid for r in recs]


def test_uid_is_stable_and_unique(export):
    recs, _ = build_corpus([export], ENTS, salt=SALT)
    assert len({r.uid for r in recs}) == len(recs)
    assert recs[0].uid == build_corpus([export], ENTS, salt=b"x")[0][0].uid


def _synthetic(n_neg, n_other):
    from reptech_ml.corpus import CorpusRecord
    mk = lambda i, s, src: CorpusRecord(uid=f"u{i}", source_type=src, channel=None, lang=None,
                                        published_at=None, author_pseudo=None, text="t",
                                        text_masked="t", target_entity="x", mention_kind="implicit",
                                        tool_sentiment=s)
    recs = [mk(i, -0.8, "post") for i in range(n_neg)]
    recs += [mk(n_neg + i, 0.5 if i % 2 else None, "post" if i % 3 else "news") for i in range(n_other)]
    return recs


def test_sample_is_deterministic_and_oversamples_negatives():
    recs = _synthetic(100, 900)
    s1 = stratified_sample(recs, 200, neg_oversample=2.0, seed=13)
    s2 = stratified_sample(recs, 200, neg_oversample=2.0, seed=13)
    assert [r.uid for r in s1] == [r.uid for r in s2]
    assert len(s1) == 200 and len({r.uid for r in s1}) == 200
    neg_share = sum(r.tool_sentiment == -0.8 for r in s1) / len(s1)
    assert neg_share > 0.1 * 1.5          # nel corpus è 10%


def test_sample_larger_than_corpus_returns_all():
    recs = _synthetic(5, 5)
    assert len(stratified_sample(recs, 50)) == 10


def test_cli_corpus_build(export, tmp_path, monkeypatch, capsys):
    from reptech_ml.cli import main

    ents = tmp_path / "enti.json"
    ents.write_text(json.dumps({"entities": [
        {"id": "xyz", "denominazione": "Banca XYZ", "account": {"x": ["bancaxyz"]}},
        {"id": "abc", "denominazione": "Banca ABC", "keyword": ["banca abc"]}]}), encoding="utf-8")
    out = tmp_path / "corpus.jsonl"
    monkeypatch.delenv("REPTECH_PSEUDO_SALT", raising=False)
    with pytest.raises(SystemExit):
        main(["corpus", "build", "--dict-enti", str(ents), "--in", str(export), "--out", str(out)])
    monkeypatch.setenv("REPTECH_PSEUDO_SALT", "s3cret")
    main(["corpus", "build", "--dict-enti", str(ents), "--in", str(export), "--out", str(out)])
    stats = json.loads(capsys.readouterr().out)
    assert stats["written"] == len(read_jsonl(out)) == 3
