"""Giri rimasti a metà (worker spento, riavviato o sostituito da una nuova revisione): il worker vivo li
riconosce dal battito fermo e li rimette in coda, senza aspettare il proprio riavvio."""
from __future__ import annotations

import time as _t
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy.orm import sessionmaker

from app.models import RdiRun
from app.reptech import rdi_jobs as J

FILES = {"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")}


def _run(db, org):
    return J.create_run(db, org, files=FILES, overrides=None, label=None, user=None)


def _age(db, run, seconds):
    """Battito del giro `seconds` secondi fa."""
    p = dict(run.progress or {})
    p["battito"] = (J._now() - timedelta(seconds=seconds)).isoformat()
    run.progress = p
    db.commit()


def test_claim_records_worker_and_heartbeat(db, db_org_id):
    run = _run(db, db_org_id)
    J.claim_next(db, worker="w1")
    db.refresh(run)
    assert run.status == "running" and run.progress["worker"] == "w1" and run.progress["battito"]


def test_orphan_without_heartbeat_goes_back_to_queue(db, db_org_id):
    run = _run(db, db_org_id)
    J.claim_next(db, worker="vecchio")
    _age(db, run, J.ORPHAN_SECONDS + 5)
    assert J.requeue_orphans(db) == 1
    db.refresh(run)
    assert run.status == "queued" and run.started_at is None
    assert run.progress["riprese"] == 1
    assert "rimesso in coda" in run.progress["log"][-1]
    assert J.claim_next(db, worker="nuovo").id == run.id          # il worker vivo lo riprende


def test_run_with_fresh_heartbeat_is_left_alone(db, db_org_id):
    run = _run(db, db_org_id)
    J.claim_next(db, worker="altro")
    _age(db, run, 10)
    assert J.requeue_orphans(db) == 0
    db.refresh(run)
    assert run.status == "running"


def test_orphan_cancel_request_is_closed(db, db_org_id):
    run = _run(db, db_org_id)
    J.claim_next(db, worker="vecchio")
    run.status = "cancel_requested"
    db.commit()
    _age(db, run, J.ORPHAN_SECONDS + 5)
    J.requeue_orphans(db)
    db.refresh(run)
    assert run.status == "cancelled" and run.finished_at is not None


def test_run_that_keeps_killing_the_worker_fails_after_max_resumes(db, db_org_id):
    run = _run(db, db_org_id)
    for _ in range(J.MAX_RESUMES):
        J.claim_next(db, worker="w")
        _age(db, run, J.ORPHAN_SECONDS + 5)
        J.requeue_orphans(db)
        db.refresh(run)
        assert run.status == "queued"
    J.claim_next(db, worker="w")
    _age(db, run, J.ORPHAN_SECONDS + 5)
    J.requeue_orphans(db)
    db.refresh(run)
    assert run.status == "failed" and "interrotto" in run.error and run.finished_at is not None


def test_legacy_running_row_without_heartbeat_uses_started_at(db, db_org_id):
    run = _run(db, db_org_id)
    run.status, run.started_at = "running", J._now() - timedelta(seconds=J.ORPHAN_SECONDS + 5)
    run.progress = {"stage": "x", "frac": 0.1, "log": []}
    db.commit()
    assert J.requeue_orphans(db) == 1
    fresh = _run(db, db_org_id)
    fresh.status, fresh.started_at, fresh.progress = "running", J._now(), {"stage": "x", "frac": 0.1, "log": []}
    db.commit()
    assert J.requeue_orphans(db) == 0


def test_heartbeat_is_written_during_long_steps(db, db_engine, db_org_id, monkeypatch):
    """Un passo lungo senza `progress` (es. topic modeling) e senza LLM: il battito si aggiorna lo stesso."""
    monkeypatch.setattr(J, "LIVE_LLM_SECONDS", 0.02)
    monkeypatch.setattr(J, "RUN_BEAT_SECONDS", 0.05)
    run = _run(db, db_org_id)
    S = sessionmaker(bind=db_engine)
    J.claim_next(db, worker="w")
    beats = set()

    def runner(inputs, out, cfg, progress, embedder, llm, live=None):
        progress("task 3 — topic modeling", 0.6)
        deadline = _t.monotonic() + 3
        while _t.monotonic() < deadline and len(beats) < 3:
            with S() as s:
                beats.add(s.get(RdiRun, run.id).progress.get("battito"))
            _t.sleep(0.02)
        (Path(out) / "x.txt").write_text("ok")
        return SimpleNamespace(ok=True, seconds=1.0, tasks={}, validation=[], data={}, taxonomy={})
    assert J.process(S, run.id, runner=runner, llm=False, worker="w") == "done"
    assert len(beats) >= 3


def test_resumed_elsewhere_the_old_worker_stops_and_does_not_overwrite(db, db_engine, db_org_id):
    run = _run(db, db_org_id)
    S = sessionmaker(bind=db_engine)
    J.claim_next(db, worker="vecchio")

    def runner(inputs, out, cfg, progress, embedder, llm, live=None):
        with S() as s:                                   # nel frattempo il giro è stato ripreso da un altro
            r = s.get(RdiRun, run.id)
            r.progress = {**r.progress, "worker": "nuovo"}
            s.commit()
        progress("passo", 1.0)
        raise AssertionError("non deve arrivare qui")
    assert J.process(S, run.id, runner=runner, llm=False, worker="vecchio") == "superseded"
    db.refresh(run)
    assert run.status == "running" and run.progress["worker"] == "nuovo"


def test_worker_check_orphans_requeues_and_never_raises(db, db_engine, db_org_id):
    from app.reptech import worker as W
    S = sessionmaker(bind=db_engine)
    run = _run(db, db_org_id)
    J.claim_next(db, worker="morto")
    _age(db, run, J.ORPHAN_SECONDS + 5)
    assert W.check_orphans(S) == 1
    db.refresh(run)
    assert run.status == "queued"

    def broken():
        raise RuntimeError("db giù")
    assert W.check_orphans(broken) == 0
