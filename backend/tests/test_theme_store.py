from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

import app.metrics.theme_store as store_mod
from app.metrics.theme_store import assign_from_store, load_theme_assignments
from app.metrics.themes import assign_themes
from app.models import Mention, MentionTheme, Project, ProjectThemes

TAX = [{"id": "a", "name": "A", "description": "", "keywords": ["consegna"]},
       {"id": "b", "name": "B", "description": "", "keywords": ["prezzo"]}]


def _seed(db_engine, org_id, texts):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Store", org_id=org_id)
        s.add(p); s.flush()
        for i, t in enumerate(texts):
            s.add(Mention(project_id=p.id, text=t, author_handle=f"@u{i}", url=f"http://x/{i}",
                          sentiment=0.5, channel="tw",
                          published_at=datetime(2026, 1, 10 + i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def _add_taxonomy(db_engine, pid, themes=TAX):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.add(ProjectThemes(project_id=pid, themes=themes, sample_size=1, model="m"))
        s.commit()


def _counting_assign(monkeypatch):
    calls = {"n": 0}
    real = store_mod.assign_themes

    def wrapper(rows, taxonomy):
        calls["n"] += 1
        return real(rows, taxonomy)

    monkeypatch.setattr(store_mod, "assign_themes", wrapper)
    return calls


def test_assign_from_store_mirrors_oracle():
    rows = [{"id": 1, "text": "la consegna e' in ritardo"},
            {"id": 2, "text": "prezzo alto e consegna lenta"},
            {"id": 3, "text": "nulla di rilevante"}]
    by_live, cls_live = assign_themes(rows, TAX)
    mapping = {1: ["a"], 2: ["a", "b"]}
    by_store, cls_store = assign_from_store(rows, TAX, mapping)
    assert cls_store == cls_live
    assert {k: [r["id"] for r in v] for k, v in by_store.items()} == \
           {k: [r["id"] for r in v] for k, v in by_live.items()}
    assert by_store["a"][0] is rows[0]  # STESSI oggetti (identita', serve a _explain/overlap)


def test_load_returns_none_without_taxonomy(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, ["consegna ok"])
    S = sessionmaker(bind=db_engine)
    with S() as s:
        assert load_theme_assignments(s, pid) is None


def test_self_heal_populates_once(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id, ["la consegna tarda", "prezzo caro", "altro"])
    _add_taxonomy(db_engine, pid)
    calls = _counting_assign(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        m1 = load_theme_assignments(s, pid)   # tabella vuota -> self-heal
        assert calls["n"] == 1
        assert m1 and set(m1.keys())          # qualcosa e' stato abbinato
    with S() as s:
        m2 = load_theme_assignments(s, pid)   # marker valido -> lettura pura
        assert calls["n"] == 1
        assert m2 == m1


def test_stale_marker_triggers_rebuild(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id, ["la consegna tarda"])
    _add_taxonomy(db_engine, pid)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        load_theme_assignments(s, pid)
    # nuova mention SENZA append -> count cambia -> marker disallineato
    with S() as s:
        s.add(Mention(project_id=pid, text="altra consegna", author_handle="@z", url="http://x/z",
                      sentiment=0.1, channel="tw",
                      published_at=datetime(2026, 2, 1, tzinfo=timezone.utc)))
        s.commit()
    calls = _counting_assign(monkeypatch)
    with S() as s:
        m = load_theme_assignments(s, pid)
        assert calls["n"] == 1                # rebuild completo
        assert len(m) == 2                     # entrambe le mention con "consegna"


def test_generate_populates_store(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, ["consegna in ritardo oggi", "il prezzo e' caro"])
    r = client.post(f"/projects/{pid}/themes/generate")
    assert r.status_code == 200
    S = sessionmaker(bind=db_engine)
    with S() as s:
        n = s.query(func.count(MentionTheme.id)).filter(MentionTheme.project_id == pid).scalar()
        assert n >= 2                          # consegne+prezzi matchano
        tax = s.query(ProjectThemes).filter_by(project_id=pid).one()
        assert tax.assignments_data_ver == 2


def test_confirm_appends_incrementally(client, db_engine, db_org_id, monkeypatch):
    import io
    pid = _seed(db_engine, db_org_id, ["la consegna tarda"])
    _add_taxonomy(db_engine, pid)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        load_theme_assignments(s, pid)         # popola (marker=1)
    calls = _counting_assign(monkeypatch)
    csv = b"Author,Message,Date\n@n1,consegna pessima,2026-03-01\n@n2,prezzo ok,2026-03-02\n"
    prev = client.post(f"/projects/{pid}/ingest/preview",
                       files={"files": ("f.csv", io.BytesIO(csv), "text/csv")}).json()
    fp = prev["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    r = client.post(f"/projects/{pid}/ingest/confirm",
                    json={"upload_id": prev["upload_id"],
                          "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping, "source_tool": None}]})
    assert r.status_code == 200
    assert calls["n"] == 1                     # UN match incrementale (solo righe nuove)
    with S() as s:
        tax = s.query(ProjectThemes).filter_by(project_id=pid).one()
        assert tax.assignments_data_ver == 3   # 1 + 2 nuove
        m = load_theme_assignments(s, pid)
        assert calls["n"] == 1                 # niente rebuild: append valido
        assert len(m) == 3                     # consegna×2 + prezzo


def test_append_skips_when_already_stale(client, db_engine, db_org_id, monkeypatch):
    from app.metrics.theme_store import append_assignments
    pid = _seed(db_engine, db_org_id, ["la consegna tarda"])
    _add_taxonomy(db_engine, pid)              # marker None = mai popolato -> "stantio"
    S = sessionmaker(bind=db_engine)
    calls = _counting_assign(monkeypatch)
    with S() as s:
        ds_ids = [d for (d,) in s.execute(select(Mention.dataset_id).where(Mention.project_id == pid)) if d]
        append_assignments(s, pid, ds_ids or [999])
        assert calls["n"] == 0                 # non appende su stato invalido


def test_unique_constraint_blocks_duplicate_pairs(client, db_engine, db_org_id):
    import pytest
    from sqlalchemy.exc import IntegrityError
    pid = _seed(db_engine, db_org_id, ["la consegna tarda"])
    _add_taxonomy(db_engine, pid)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        load_theme_assignments(s, pid)  # popola
    with S() as s:
        row = s.execute(select(MentionTheme).limit(1)).scalar_one()
        s.add(MentionTheme(project_id=row.project_id, mention_id=row.mention_id,
                           theme_id=row.theme_id, tax_ref=row.tax_ref))
        with pytest.raises(IntegrityError):
            s.commit()


def test_rebuild_recheck_skips_when_already_healed(client, db_engine, db_org_id, monkeypatch):
    from app.metrics.theme_store import rebuild_assignments, _latest_tax_row
    pid = _seed(db_engine, db_org_id, ["la consegna tarda"])
    _add_taxonomy(db_engine, pid)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        load_theme_assignments(s, pid)          # heal completo (marker valido)
    calls = _counting_assign(monkeypatch)
    with S() as s:
        tax = _latest_tax_row(s, pid)
        m = rebuild_assignments(s, pid, tax.themes, tax)  # marker gia' valido -> no-op read
        assert calls["n"] == 0
        assert len(m) == 1
