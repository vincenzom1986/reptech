from __future__ import annotations
import hashlib
import re

_NORM_RE = re.compile(r"\s+")
_URL_RE = re.compile(r"https?://\S+|@\w+")


def norm_text(t: str | None) -> str:
    t = _URL_RE.sub("", (t or "").lower())
    return _NORM_RE.sub(" ", t).strip()


def dup_cluster_key(author_handle: str | None, text: str | None) -> str | None:
    """Chiave stabile del cluster near-dup, 1:1 con la tuple (author_norm, norm_text) usata
    da mark_duplicates. None se il testo normalizzato è vuoto (riga mai candidata)."""
    nt = norm_text(text)
    if not nt:
        return None
    author = (author_handle or "").strip().lower()
    return hashlib.sha1(f"{author}\x00{nt}".encode()).hexdigest()


def mark_duplicates(rows: list[dict], min_cluster: int = 5) -> set[int]:
    """Ids da marcare is_duplicate=True: per ogni cluster (author_handle, norm_text(text))
    con >= min_cluster copie, tutte tranne la prima (ordine per id). Testo vuoto: ignorato.
    Multi-autore con stesso testo → cluster distinti di size 1 → mai marcati."""
    clusters: dict[tuple, list[int]] = {}
    for r in rows:
        key_text = norm_text(r.get("text"))
        if not key_text:
            continue
        key = ((r.get("author_handle") or "").strip().lower(), key_text)
        clusters.setdefault(key, []).append(int(r["id"]))
    dup: set[int] = set()
    for ids in clusters.values():
        if len(ids) >= min_cluster:
            dup.update(sorted(ids)[1:])   # tieni la prima
    return dup


def recompute_duplicates_full(db, project_id: int, min_cluster: int = 5) -> int:
    """Ricalcolo completo (reset + mark su TUTTE le righe; fetcha text). Per test/rebuild."""
    from app.models import Mention
    rows = [{"id": m.id, "author_handle": m.author_handle, "text": m.text}
            for m in db.query(Mention.id, Mention.author_handle, Mention.text)
                       .filter(Mention.project_id == project_id).all()]
    dup = mark_duplicates(rows, min_cluster=min_cluster)
    db.query(Mention).filter(Mention.project_id == project_id).update(
        {Mention.is_duplicate: False}, synchronize_session=False)
    if dup:
        for i in range(0, len(dup_list := sorted(dup)), 1000):
            db.query(Mention).filter(Mention.id.in_(dup_list[i:i + 1000])).update(
                {Mention.is_duplicate: True}, synchronize_session=False)
    db.commit()
    return len(dup)


def recompute_duplicates(db, project_id: int, dataset_ids, min_cluster: int = 5) -> int:
    """Incrementale: marca is_duplicate=True (additivo) sui soli cluster toccati dalle righe
    dei dataset_ids appena importati. NON fetcha text. Ritorna il numero di righe NUOVE marcate.
    All'import i cluster solo crescono (id nuovi piu' alti) → il min-id resta stabile e non si
    de-marca mai → parita' col ricalcolo completo (per induzione)."""
    from app.models import Mention
    dataset_ids = list(dataset_ids)
    if not dataset_ids:
        return 0
    # 1. chiavi dei cluster toccati dalle righe nuove (nessun text)
    new_keys = [k for (k,) in db.query(Mention.dup_cluster_key).filter(
        Mention.project_id == project_id,
        Mention.dataset_id.in_(dataset_ids),
        Mention.dup_cluster_key.isnot(None)).distinct().all()]
    if not new_keys:
        return 0
    # 2. membership completa dei cluster toccati (esistenti + nuove), IN a chunk, senza text
    members: dict[str, list[tuple[int, bool | None]]] = {}
    for i in range(0, len(new_keys), 1000):
        chunk = new_keys[i:i + 1000]
        for mid, key, isdup in db.query(
                Mention.id, Mention.dup_cluster_key, Mention.is_duplicate).filter(
                Mention.project_id == project_id,
                Mention.dup_cluster_key.in_(chunk)).all():
            members.setdefault(key, []).append((mid, isdup))
    # 3. per ogni cluster >= min_cluster: all-but-first (min-id) non ancora True
    to_mark: list[int] = []
    for rows in members.values():
        if len(rows) < min_cluster:
            continue
        rows.sort(key=lambda r: r[0])
        for mid, isdup in rows[1:]:
            if isdup is not True:
                to_mark.append(mid)
    # 4. UPDATE additivo (mai False), a chunk
    for i in range(0, len(to_mark), 1000):
        db.query(Mention).filter(Mention.id.in_(to_mark[i:i + 1000])).update(
            {Mention.is_duplicate: True}, synchronize_session=False)
    db.commit()
    return len(to_mark)
