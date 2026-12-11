"""Revisione dei casi incerti: modello dati, decisioni, registro, metodologia."""
from __future__ import annotations

import json

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import RdiCorrection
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
