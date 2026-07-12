"""Store materializzato brand->mention: self-heal, staleness, append, concorrenza."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.metrics import brand_store
from app.models.dataset import Dataset
from app.models.index_config import IndexConfig
from app.models.mention import Mention
from app.models.mention_brand import MentionBrand
from app.models.project import Project

BRANDS = [{"name": "Acme", "keywords": ["acme"]},
          {"name": "Beta", "keywords": ["beta", "betacorp"]}]


def _seed(db_engine, org_id, texts):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="brandstore", org_id=org_id)
        s.add(p); s.flush()
        for i, t in enumerate(texts):
            s.add(Mention(project_id=p.id, text=t,
                          author_handle=f"@u{i}", url=f"http://x/{i}", sentiment=0.5,
                          channel="tw", published_at=datetime(2026, 1, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def _seed_dataset(db_engine, pid, texts, tag):
    """Crea un Dataset REALE (dataset_id e' FK -> Postgres la impone, a differenza
    di SQLite che la lascia passare senza PRAGMA foreign_keys) + mention associate.
    Ritorna l'id del dataset creato."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        ds = Dataset(project_id=pid, filename=f"{tag}.csv")
        s.add(ds); s.flush()
        for i, t in enumerate(texts):
            s.add(Mention(project_id=pid, dataset_id=ds.id, text=t,
                          author_handle=f"@{tag}{i}", url=f"http://x/{tag}{i}", sentiment=0.5,
                          channel="tw", published_at=datetime(2026, 3, 1, tzinfo=timezone.utc)))
        s.commit()
        return ds.id


def _set_brands(db_engine, pid, brands):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        cfg = s.query(IndexConfig).filter(IndexConfig.project_id == pid).first()
        if cfg is None:
            from app.metrics.indices import DEFAULT_INDEX_CONFIG
            import copy
            cfg = IndexConfig(project_id=pid, config=copy.deepcopy(DEFAULT_INDEX_CONFIG))
            s.add(cfg)
        cfg.config = {**cfg.config, "tracked_brands": brands}
        s.commit()


@pytest.fixture
def counting_assign(monkeypatch):
    calls = {"n": 0}
    real = brand_store.assign_themes

    def wrapper(rows, taxonomy):
        calls["n"] += 1
        return real(rows, taxonomy)

    monkeypatch.setattr(brand_store, "assign_themes", wrapper)
    return calls


def test_load_selfheals_once(db_engine, db_org_id, counting_assign):
    pid = _seed(db_engine, db_org_id, ["amo acme", "beta rules", "niente"])
    _set_brands(db_engine, pid, BRANDS)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        ids1 = brand_store.load_brand_ids(s, pid, "acme")
        assert counting_assign["n"] == 1 and len(ids1) == 1
        ids2 = brand_store.load_brand_ids(s, pid, "acme")
        assert counting_assign["n"] == 1 and ids2 == ids1  # niente ri-scan
        assert len(brand_store.load_brand_ids(s, pid, "beta")) == 1


def test_sig_change_rebuilds(db_engine, db_org_id, counting_assign):
    pid = _seed(db_engine, db_org_id, ["amo acme", "beta rules", "niente"])
    _set_brands(db_engine, pid, BRANDS)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        brand_store.load_brand_ids(s, pid, "acme")
    assert counting_assign["n"] == 1
    # cambia la config tracked_brands -> firma diversa -> rebuild al prossimo load
    _set_brands(db_engine, pid, [{"name": "Acme", "keywords": ["acme", "acmecorp"]},
                                  {"name": "Beta", "keywords": ["beta", "betacorp"]}])
    with S() as s:
        ids = brand_store.load_brand_ids(s, pid, "acme")
        assert counting_assign["n"] == 2   # rebuild completo
        assert len(ids) == 1


def test_count_change_rebuilds(db_engine, db_org_id, counting_assign):
    pid = _seed(db_engine, db_org_id, ["amo acme"])
    _set_brands(db_engine, pid, BRANDS)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        brand_store.load_brand_ids(s, pid, "acme")
    assert counting_assign["n"] == 1
    # nuova mention SENZA append -> count cambia -> marker disallineato
    with S() as s:
        s.add(Mention(project_id=pid, text="altro acme qui", author_handle="@z",
                      url="http://x/z", sentiment=0.1, channel="tw",
                      published_at=datetime(2026, 2, 1, tzinfo=timezone.utc)))
        s.commit()
    with S() as s:
        ids = brand_store.load_brand_ids(s, pid, "acme")
        assert counting_assign["n"] == 2   # rebuild completo
        assert len(ids) == 2


def test_append_only_new_mentions(db_engine, db_org_id, counting_assign):
    pid = _seed(db_engine, db_org_id, [])
    _seed_dataset(db_engine, pid, ["amo acme"], "d1")
    _set_brands(db_engine, pid, BRANDS)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        brand_store.load_brand_ids(s, pid, "acme")   # popola (marker=1)
    assert counting_assign["n"] == 1
    ds2 = _seed_dataset(db_engine, pid, ["acme di nuovo", "beta forte"], "d2")
    with S() as s:
        brand_store.append_brand_assignments(s, pid, [ds2])
        assert counting_assign["n"] == 2   # UN match incrementale (solo righe nuove)
    with S() as s:
        cfg = s.query(IndexConfig).filter(IndexConfig.project_id == pid).one()
        assert cfg.brand_data_ver == 3     # 1 + 2 nuove
        ids = brand_store.load_brand_ids(s, pid, "acme")
        assert counting_assign["n"] == 2   # niente rebuild: append valido
        assert len(ids) == 2               # "amo acme" + "acme di nuovo"
        assert len(brand_store.load_brand_ids(s, pid, "beta")) == 1


def test_append_refuses_stale_marker(db_engine, db_org_id, counting_assign):
    pid = _seed(db_engine, db_org_id, [])
    ds1 = _seed_dataset(db_engine, pid, ["amo acme"], "d1")
    _set_brands(db_engine, pid, BRANDS)   # marker None = mai popolato -> "stantio"
    S = sessionmaker(bind=db_engine)
    with S() as s:
        brand_store.append_brand_assignments(s, pid, [ds1])
        assert counting_assign["n"] == 0   # non appende su stato invalido (mai popolato)


def test_rebuild_recheck_is_noop(db_engine, db_org_id, counting_assign):
    pid = _seed(db_engine, db_org_id, ["amo acme"])
    _set_brands(db_engine, pid, BRANDS)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        brand_store.load_brand_ids(s, pid, "acme")   # heal completo (marker valido)
    assert counting_assign["n"] == 1
    with S() as s:
        brand_store.rebuild_brand_assignments(s, pid)   # marker gia' valido -> no-op read
        assert counting_assign["n"] == 1
        ids = brand_store.load_brand_ids(s, pid, "acme")
        assert counting_assign["n"] == 1
        assert len(ids) == 1


def test_unique_constraint_blocks_duplicates(db_engine, db_org_id):
    from sqlalchemy.exc import IntegrityError
    pid = _seed(db_engine, db_org_id, ["amo acme"])
    _set_brands(db_engine, pid, BRANDS)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        brand_store.load_brand_ids(s, pid, "acme")   # popola
    with S() as s:
        row = s.execute(select(MentionBrand).limit(1)).scalar_one()
        s.add(MentionBrand(project_id=row.project_id, mention_id=row.mention_id,
                           brand_key=row.brand_key))
        with pytest.raises(IntegrityError):
            s.commit()


def test_no_brands_configured_empty_store(db_engine, db_org_id, counting_assign):
    pid = _seed(db_engine, db_org_id, ["amo acme"])
    # nessuna IndexConfig mai creata per il progetto: store vuoto senza self-heal
    S = sessionmaker(bind=db_engine)
    with S() as s:
        ids = brand_store.load_brand_ids(s, pid, "acme")
        assert ids == []
        assert counting_assign["n"] == 0
