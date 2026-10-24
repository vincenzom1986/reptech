"""`theme_mentions` must answer from the materialized `mention_theme` store when it is
valid, with the same ids, total and order as the live keyword path."""

from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api import themes as themes_api
from app.metrics.theme_store import load_theme_assignments, store_is_valid
from app.models import Mention, Project, ProjectThemes

TAX = [{"id": "energia", "name": "Energia", "description": "", "keywords": ["eni", "gas"]},
       {"id": "altro", "name": "Altro", "description": "", "keywords": ["venezia"]}]


def _seed(db_engine, org_id, n=70):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=org_id)
        s.add(p)
        s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=TAX))
        rows = []
        for i in range(n):
            text = "eni e gas oggi" if i % 3 else "venice beach"  # 'venice' never matches
            rows.append(Mention(project_id=p.id, channel="x" if i % 2 else "y", text=text,
                                sentiment=0.0, spam=(i == 5),
                                published_at=datetime(2026, 5, 1 + i % 20, 12, tzinfo=timezone.utc)))
        rows.append(Mention(project_id=p.id, channel="x", text="gas senza data", published_at=None))
        s.add_all(rows)
        s.commit()
        return p.id


def _live(db, pid, **kw):
    return themes_api._theme_mentions_payload(db, pid, "energia", use_store=False, **kw)


def _store(db, pid, **kw):
    return themes_api._theme_mentions_payload(db, pid, "energia", use_store=True, **kw)


def test_store_path_matches_live_path(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as db:
        load_theme_assignments(db, pid)  # populates the store
        assert store_is_valid(db, pid, themes_api._latest_taxonomy(db, pid))
        for kw in ({}, {"channel": "x"}, {"frm": "2026-05-10"}, {"exclude_spam": False},
                   {"frm": "2026-05-03", "to": "2026-05-06", "channel": "y"}):
            live, store = _live(db, pid, **kw), _store(db, pid, **kw)
            assert store["total"] == live["total"], kw
            assert {m["id"] for m in store["mentions"]} == {m["id"] for m in live["mentions"]}, kw
            assert [m["published_at"] for m in store["mentions"]] == [m["published_at"] for m in live["mentions"]], kw
            assert store["mentions"] and set(store["mentions"][0]) == set(themes_api._MENTION_COLS)


def test_store_path_caps_at_50_with_full_total(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, n=90)
    S = sessionmaker(bind=db_engine)
    with S() as db:
        load_theme_assignments(db, pid)
        out = _store(db, pid, exclude_spam=False)
        assert out["total"] == 60 + 1 and len(out["mentions"]) == 50
        assert out["mentions"][-1]["published_at"] is not None  # null dates sort last


def test_stale_store_falls_back_to_live(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as db:
        load_theme_assignments(db, pid)
        db.add(Mention(project_id=pid, channel="x", text="nuovo post su eni",
                       published_at=datetime(2026, 6, 1, tzinfo=timezone.utc)))
        db.commit()
        tax = themes_api._latest_taxonomy(db, pid)
        assert not store_is_valid(db, pid, tax)
        out = themes_api._theme_mentions_payload(db, pid, "energia")
        assert out["total"] == _live(db, pid)["total"]
        assert out["mentions"][0]["text"] == "nuovo post su eni"
