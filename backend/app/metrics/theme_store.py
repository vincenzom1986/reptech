"""Assegnazioni tema->mention materializzate (tabella mention_theme).

L'ORACOLO resta assign_themes: questo modulo lo esegue e ne persiste l'output
(generazione temi, append al confirm, self-heal), poi i consumer ricostruiscono
by_theme dalla mappa con assign_from_store (stessi oggetti riga, stesso ordine,
stesso shape) -> parita' per costruzione.
"""
from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.metrics.themes import assign_themes
from app.models import Mention, MentionTheme, ProjectThemes

_BATCH = 1000


def assign_from_store(rows: list[dict], taxonomy: list[dict],
                      assignments: dict[int, list[str]]) -> tuple[dict[str, list[dict]], int]:
    """Mirror puro di assign_themes a partire dalla mappa materializzata.

    Appende gli STESSI oggetti riga (theme_network usa id(r) per la
    co-occorrenza) nell'ordine di iterazione delle rows, come l'oracolo."""
    by_theme: dict[str, list[dict]] = {t["id"]: [] for t in taxonomy}
    classified = 0
    for r in rows:
        matched = False
        for tid in assignments.get(r["id"], ()):
            bucket = by_theme.get(tid)
            if bucket is not None:
                bucket.append(r)
                matched = True
        if matched:
            classified += 1
    return by_theme, classified


def _mention_count(db: Session, project_id: int) -> int:
    return db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar() or 0


def _latest_tax_row(db: Session, project_id: int) -> ProjectThemes | None:
    return (db.query(ProjectThemes).filter(ProjectThemes.project_id == project_id)
            .order_by(ProjectThemes.created_at.desc(), ProjectThemes.id.desc()).first())


def _match_rows(db: Session, project_id: int, taxonomy: list[dict],
                mention_ids: list[int] | None = None) -> dict[int, list[str]]:
    """Esegue l'oracolo su (id, text) e ritorna {mention_id: [theme_id,...]}."""
    stmt = select(Mention.id, Mention.text).where(Mention.project_id == project_id)
    if mention_ids is not None:
        stmt = stmt.where(Mention.id.in_(mention_ids))
    rows = [{"id": i, "text": t} for i, t in db.execute(stmt)]
    by_theme, _ = assign_themes(rows, taxonomy)
    out: dict[int, list[str]] = {}
    for tid, trows in by_theme.items():
        for r in trows:
            out.setdefault(r["id"], []).append(tid)
    return out


def _write(db: Session, project_id: int, mapping: dict[int, list[str]], tax_ref: int) -> None:
    payload = [{"project_id": project_id, "mention_id": mid, "theme_id": tid, "tax_ref": tax_ref}
               for mid, tids in mapping.items() for tid in tids]
    for i in range(0, len(payload), _BATCH):
        db.bulk_insert_mappings(MentionTheme, payload[i:i + _BATCH])


def rebuild_assignments(db: Session, project_id: int, taxonomy: list[dict],
                        tax_row: ProjectThemes) -> dict[int, list[str]]:
    """Rebuild completo: DELETE + match integrale + marker. Committa.

    Lock sulla riga taxonomy + ri-check del marker: due self-heal concorrenti
    non possono piu' inserire doppioni (il secondo trova il marker valido e
    legge; la UNIQUE uq_mention_theme_pair resta come rete di sicurezza).
    with_for_update e' no-op tollerato su SQLite (single-writer comunque)."""
    locked = (db.query(ProjectThemes)
              .filter(ProjectThemes.id == tax_row.id)
              .with_for_update()
              .one())
    current = _mention_count(db, project_id)
    if locked.assignments_data_ver == current:
        # un altro healer ha appena ricostruito: leggi e basta
        pairs = db.execute(
            select(MentionTheme.mention_id, MentionTheme.theme_id)
            .where(MentionTheme.project_id == project_id, MentionTheme.tax_ref == locked.id))
        out: dict[int, list[str]] = {}
        for mid, tid in pairs:
            out.setdefault(mid, []).append(tid)
        db.commit()  # rilascia il lock
        return out
    db.execute(delete(MentionTheme).where(MentionTheme.project_id == project_id))
    mapping = _match_rows(db, project_id, taxonomy)
    _write(db, project_id, mapping, locked.id)
    locked.assignments_data_ver = current
    db.add(locked)
    db.commit()
    return mapping


def store_is_valid(db: Session, project_id: int, tax_row: ProjectThemes | None) -> bool:
    """True when `mention_theme` reflects the latest taxonomy and every current mention."""
    return tax_row is not None and tax_row.assignments_data_ver == _mention_count(db, project_id)


def load_theme_assignments(db: Session, project_id: int) -> dict[int, list[str]] | None:
    """None se il progetto non ha taxonomy. Self-heal se assente/stantio."""
    tax_row = _latest_tax_row(db, project_id)
    if tax_row is None:
        return None
    current = _mention_count(db, project_id)
    if tax_row.assignments_data_ver == current:
        pairs = db.execute(
            select(MentionTheme.mention_id, MentionTheme.theme_id)
            .where(MentionTheme.project_id == project_id, MentionTheme.tax_ref == tax_row.id)
        )
        out: dict[int, list[str]] = {}
        for mid, tid in pairs:
            out.setdefault(mid, []).append(tid)
        return out
    return rebuild_assignments(db, project_id, tax_row.themes, tax_row)


def append_assignments(db: Session, project_id: int, dataset_ids: list[int]) -> None:
    """Append incrementale al confirm (post-commit). No-op senza taxonomy.

    Se gli assignments correnti sono GIA' invalidi non appende (lascerebbe un
    marker valido con buchi): il self-heal fara' il rebuild completo."""
    tax_row = _latest_tax_row(db, project_id)
    if tax_row is None or not dataset_ids:
        return
    new_ids = [i for (i,) in db.execute(
        select(Mention.id).where(Mention.project_id == project_id,
                                 Mention.dataset_id.in_(dataset_ids)))]
    if not new_ids:
        return
    expected_before = _mention_count(db, project_id) - len(new_ids)
    if tax_row.assignments_data_ver != expected_before:
        return  # gia' stantio: rebuild al prossimo load
    mapping = _match_rows(db, project_id, tax_row.themes, mention_ids=new_ids)
    _write(db, project_id, mapping, tax_row.id)
    tax_row.assignments_data_ver = expected_before + len(new_ids)
    db.add(tax_row)
    db.commit()
