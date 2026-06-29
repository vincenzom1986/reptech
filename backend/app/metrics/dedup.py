from __future__ import annotations
import re

_NORM_RE = re.compile(r"\s+")
_URL_RE = re.compile(r"https?://\S+|@\w+")


def norm_text(t: str | None) -> str:
    t = _URL_RE.sub("", (t or "").lower())
    return _NORM_RE.sub(" ", t).strip()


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


def recompute_duplicates(db, project_id: int) -> int:
    """Ricalcola is_duplicate per tutte le mention del progetto. Ritorna n. marcate True."""
    from app.models import Mention
    rows = [{"id": m.id, "author_handle": m.author_handle, "text": m.text}
            for m in db.query(Mention.id, Mention.author_handle, Mention.text)
                       .filter(Mention.project_id == project_id).all()]
    dup = mark_duplicates(rows)
    db.query(Mention).filter(Mention.project_id == project_id).update(
        {Mention.is_duplicate: False}, synchronize_session=False)
    if dup:
        db.query(Mention).filter(Mention.id.in_(dup)).update(
            {Mention.is_duplicate: True}, synchronize_session=False)
    db.commit()
    return len(dup)
