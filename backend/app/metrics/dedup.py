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
