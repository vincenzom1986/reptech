"""Revisione dei casi incerti: modello dati, decisioni, registro, metodologia."""
from __future__ import annotations

import json

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import RdiCorrection, RdiRun
from app.reptech import rdi_jobs as J

JUNK = {"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")}


def test_run_has_review_columns_and_corrections_are_unique(db, db_org_id):
    run = J.create_run(db, db_org_id, files=JUNK, overrides=None, label=None, user=None)
    assert run.review is None and run.predictions is None
    run.review, run.predictions = {"version": 1, "tasks": {}}, {"ids": ["1"]}
    db.add(RdiCorrection(run_id=run.id, task="sentiment", post_id="1", value="negativo", confirmed_model=False))
    db.commit()
    db.refresh(run)
    assert run.review["version"] == 1 and run.predictions["ids"] == ["1"]
    db.add(RdiCorrection(run_id=run.id, task="sentiment", post_id="1", value="neutro"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    c = db.query(RdiCorrection).one()
    assert c.value == "negativo" and c.confirmed_model is False and c.created_at is not None


def test_alembic_single_head_is_the_review_migration():
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    assert ScriptDirectory.from_config(Config("alembic.ini")).get_heads() == ["d0e1f2a3b4c5"]


def test_correction_records_who_decided(db, db_org_id):
    run = J.create_run(db, db_org_id, files=JUNK, overrides=None, label=None, user=None)
    db.add(RdiCorrection(run_id=run.id, task="topic", post_id="7", value=["Carte"], decided_by="a@b.it"))
    db.commit()
    assert db.query(RdiCorrection).one().decided_by == "a@b.it"


def test_deleting_a_run_removes_its_corrections_also_on_sqlite(client, db, db_org_id):
    run = J.create_run(db, db_org_id, files=JUNK, overrides=None, label=None, user=None)
    other = J.create_run(db, db_org_id, files=JUNK, overrides=None, label=None, user=None)
    run.status = other.status = "done"
    db.add_all([RdiCorrection(run_id=run.id, task="sentiment", post_id="1", value="neutro"),
                RdiCorrection(run_id=run.id, task="topic", post_id="1", value=[]),
                RdiCorrection(run_id=other.id, task="sentiment", post_id="1", value="neutro")])
    db.commit()
    run_id, other_id = run.id, other.id
    assert client.delete(f"/rdi/runs/{run_id}").status_code == 204
    db.expire_all()
    assert db.query(RdiCorrection).filter_by(run_id=run_id).count() == 0
    assert db.query(RdiCorrection).filter_by(run_id=other_id).count() == 1
    assert db.get(RdiRun, run_id) is None


# --- validazione e applicazione delle correzioni (puro) ------------------------------------------

from app.reptech import rdi_review as RR  # noqa: E402
from app.reptech.core.rdi.taxonomy import load_taxonomy  # noqa: E402
from tests.test_rdi_product import TAX  # noqa: E402

PRED = {"ids": ["1", "2", "3"], "sentiment": ["positivo", "neutro", "negativo"],
        "topic": [["Carte"], [], ["Mutui", "Surroga"]], "tm_assign": [0, -1, 1],
        "tm_topics": [[0, "Carte e frodi", ["carta", "frode"]], [1, "Mutui", ["mutuo"]]], "llm_info": None}


def test_normalize_value_per_task():
    tax = load_taxonomy(TAX)
    assert RR.normalize_value("sentiment", "Negativo", tax=tax, tm_ids={0, 1}) == "negativo"
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("sentiment", 3, tax=tax, tm_ids={0, 1})
    assert RR.normalize_value("topic", ["surroga"], tax=tax, tm_ids=set()) == ["Mutui", "Surroga"]   # genitore aggiunto
    assert RR.normalize_value("topic", [], tax=tax, tm_ids=set()) == []
    with pytest.raises(RR.ReviewError, match="tassonomia"):
        RR.normalize_value("topic", ["Inesistente"], tax=tax, tm_ids=set())
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("topic", "Carte", tax=tax, tm_ids=set())
    assert RR.normalize_value("topic_modeling", -1, tax=tax, tm_ids={0, 1}) == -1
    assert RR.normalize_value("topic_modeling", 1, tax=tax, tm_ids={0, 1}) == 1
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("topic_modeling", 7, tax=tax, tm_ids={0, 1})
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("topic_modeling", True, tax=tax, tm_ids={0, 1})


def test_more_than_five_topics_is_rejected():
    tax = load_taxonomy(json.dumps([{"nome": f"T{i}", "parent_is_a": None, "propagazione": False}
                                    for i in range(7)]).encode())
    with pytest.raises(RR.ReviewError, match="5"):
        RR.normalize_value("topic", [f"T{i}" for i in range(6)], tax=tax, tm_ids=set())


def test_model_value_apply_and_format():
    assert RR.model_value(PRED, "topic", 2) == ["Mutui", "Surroga"]
    assert RR.model_value(PRED, "topic_modeling", 1) == -1
    sent, top, tm = RR.apply_corrections(PRED, {("sentiment", "2"): "negativo", ("topic", "2"): ["Carte"],
                                                ("topic_modeling", "2"): 0, ("sentiment", "zzz"): "neutro"})
    assert sent == ["positivo", "negativo", "negativo"] and top[1] == ["Carte"] and tm == [0, 0, 1]
    assert PRED["sentiment"][1] == "neutro"                          # gli output del modello non cambiano
    names = {"0": "Carte e frodi"}
    assert RR.fmt_value("topic", [], names) == "nessun topic"
    assert RR.fmt_value("topic", ["Mutui", "Surroga"], names) == "Mutui | Surroga"
    assert RR.fmt_value("topic_modeling", -1, names) == "-1 · outlier"
    assert RR.fmt_value("topic_modeling", 0, names) == "0 · Carte e frodi"
    assert RR.fmt_value("sentiment", "neutro", names) == "neutro"
