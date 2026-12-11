"""Revisione dei casi incerti: modello dati, decisioni, registro, metodologia."""
from __future__ import annotations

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
