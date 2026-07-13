from sqlalchemy.orm import sessionmaker
from app.models import Dataset, Mention, Project
from app.metrics.dedup import dup_cluster_key, recompute_duplicates, recompute_duplicates_full


def _insert(s, pid, dsid, rows):
    if s.get(Dataset, dsid) is None:
        s.add(Dataset(id=dsid, project_id=pid, filename=f"d{dsid}.csv"))
        s.flush()
    for r in rows:
        s.add(Mention(project_id=pid, dataset_id=dsid,
                      author_handle=r["author_handle"], text=r["text"],
                      dup_cluster_key=dup_cluster_key(r["author_handle"], r["text"])))
    s.commit()


def _state(s, pid):
    return {m.id: bool(m.is_duplicate) for m in
            s.query(Mention).filter(Mention.project_id == pid).all()}


def test_incremental_crosses_threshold_across_imports(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    s = S()
    p = Project(name="P", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
    # import 1: 3 copie promo (sotto soglia) + 1 testo unico
    _insert(s, pid, 1, [{"author_handle": "promo", "text": "compra ora"}] * 3
                        + [{"author_handle": "x", "text": "unico"}])
    n1 = recompute_duplicates(s, pid, [1])
    assert n1 == 0  # cluster promo a 3 < 5 → niente marcato
    # import 2: 2 altre copie promo → cluster attraversa la soglia (5)
    _insert(s, pid, 2, [{"author_handle": "promo", "text": "compra ora"}] * 2)
    n2 = recompute_duplicates(s, pid, [2])
    incr = _state(s, pid)
    # oracolo: full from-scratch sulla STESSA sessione
    recompute_duplicates_full(s, pid)
    full = _state(s, pid)
    assert incr == full
    assert sum(incr.values()) == 4  # 5 copie promo → 4 duplicate (tieni min-id)
    assert n2 == 4                  # marcate al 2° import: le 2 nuove + 2 esistenti sopra-soglia
    s.close()


def test_incremental_multiauthor_and_empty_preserved(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    s = S()
    p = Project(name="Q", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
    _insert(s, pid, 1,
            [{"author_handle": f"u{i}", "text": "RT virale"} for i in range(6)]   # 6 autori diversi
            + [{"author_handle": "a", "text": ""} for _ in range(6)])              # testo vuoto
    recompute_duplicates(s, pid, [1])
    incr = _state(s, pid)
    recompute_duplicates_full(s, pid)
    assert incr == _state(s, pid)
    assert sum(incr.values()) == 0  # multi-autore e testo vuoto: mai marcati
    s.close()


def test_incremental_existing_cluster_gets_new_rows(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    s = S()
    p = Project(name="R", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
    _insert(s, pid, 1, [{"author_handle": "promo", "text": "x"}] * 6)  # gia' >=5
    recompute_duplicates(s, pid, [1])
    before = _state(s, pid)
    assert sum(before.values()) == 5
    _insert(s, pid, 2, [{"author_handle": "promo", "text": "x"}] * 2)  # 2 nuove nello stesso cluster
    n = recompute_duplicates(s, pid, [2])
    assert n == 2  # solo le 2 nuove marcate; le esistenti intatte
    assert _state(s, pid) == {**before, **{k: True for k in _state(s, pid) if k not in before}}
    recompute_duplicates_full(s, pid)
    assert sum(_state(s, pid).values()) == 7  # 8 copie → 7 duplicate
    s.close()
