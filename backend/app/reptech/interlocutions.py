"""Arricchimento RepTech — stadio C: prima risposta dell'ente e reiterazioni (RF-SOCIAL-OBB-004…006).

Abbinamento interlocuzione → risposta dell'ente (una risposta per interlocuzione e viceversa):
1. metadati: post dell'account dell'ente con `parent_external_id` = id del post dell'utente,
   oppure stesso `thread_id` e menzione dell'utente;
2. euristica: post dell'account dell'ente, stesso canale, che menziona @utente entro 7 giorni.
Le coppie si assegnano in ordine di distanza temporale crescente (metadati prima dell'euristica):
ogni interlocuzione prende la risposta più vicina ancora libera. Il metodo è salvato
(`match_method`) per la spiegabilità.

Reiterazione: stesso utente → stesso ente, stesso argomento (topic primario), entro 7 giorni
dall'interlocuzione precedente; ognuna punta alla precedente (catena).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import Interlocution, Mention, MentionEnrichment

RESPONSE_WINDOW = timedelta(days=7)
REITERATION_WINDOW = timedelta(days=7)
_MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9_][A-Za-z0-9_.]*[A-Za-z0-9_]|[A-Za-z0-9_])")


def extract_mentions(text: str | None) -> set[str]:
    return {m.lower() for m in _MENTION_RE.findall(text or "")}


def _naive(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _ch(c: str | None) -> str:
    return (c or "").strip().lower()


def match_responses(interlocutions: list[dict], entity_posts: list[dict]) -> dict[int, tuple[int, str]]:
    pairs: list[tuple[int, float, int, int, str]] = []    # (priorità, secondi, il, post, metodo)
    for il in interlocutions:
        t0 = il["published_at"]
        for p in entity_posts:
            if p["entity_key"] != il["entity_key"] or p["published_at"] is None or t0 is None:
                continue
            dt = (p["published_at"] - t0).total_seconds()
            if dt <= 0:
                continue
            by_parent = bool(il.get("external_id")) and p.get("parent_external_id") == il["external_id"]
            by_thread = (bool(il.get("thread_id")) and p.get("thread_id") == il["thread_id"]
                         and il["author"] in p["mentions"])
            if by_parent or by_thread:
                pairs.append((0, dt, il["id"], p["id"], "metadata"))
            elif (dt <= RESPONSE_WINDOW.total_seconds() and _ch(p["channel"]) == _ch(il["channel"])
                  and il["author"] in p["mentions"]):
                pairs.append((1, dt, il["id"], p["id"], "heuristic"))
    pairs.sort()
    used_il, used_post, out = set(), set(), {}
    for _, _, il_id, post_id, method in pairs:
        if il_id in used_il or post_id in used_post:
            continue
        used_il.add(il_id)
        used_post.add(post_id)
        out[il_id] = (post_id, method)
    return out


def find_reiterations(interlocutions: list[dict]) -> dict[int, int]:
    groups: dict[tuple, list[dict]] = {}
    for il in interlocutions:
        if il["published_at"] is not None and il["author"]:
            groups.setdefault((il["author"], il["entity_key"]), []).append(il)
    out: dict[int, int] = {}
    for items in groups.values():
        items.sort(key=lambda x: (x["published_at"], x["id"]))
        for i, cur in enumerate(items):
            for prev in reversed(items[:i]):
                gap = cur["published_at"] - prev["published_at"]
                if gap > REITERATION_WINDOW:
                    break
                if gap > timedelta(0) and prev.get("topic") == cur.get("topic"):
                    out[cur["id"]] = prev["id"]
                    break
    return out


def run_interlocutions(db: Session, project_id: int, job: dict | None = None) -> int:
    """Ricostruisce la tabella `interlocution` del progetto (idempotente)."""
    cand = (db.query(Mention.id, Mention.external_id, Mention.thread_id, Mention.author_handle,
                     Mention.channel, Mention.published_at, MentionEnrichment.target_entity,
                     MentionEnrichment.mention_kind, MentionEnrichment.topic_primary)
            .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
            .filter(MentionEnrichment.project_id == project_id, MentionEnrichment.is_interlocution.is_(True),
                    MentionEnrichment.excluded_reason.is_(None),
                    MentionEnrichment.target_entity.isnot(None)).all())
    posts = (db.query(Mention.id, Mention.parent_external_id, Mention.thread_id, Mention.channel,
                      Mention.published_at, Mention.text, MentionEnrichment.author_entity)
             .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
             .filter(MentionEnrichment.project_id == project_id, MentionEnrichment.author_role == "ente",
                     MentionEnrichment.excluded_reason.is_(None)).all())
    ils = [{"id": r.id, "external_id": (r.external_id or "").strip() or None,
            "thread_id": (r.thread_id or "").strip() or None, "entity_key": r.target_entity,
            "author": (r.author_handle or "").strip().lstrip("@").lower(), "channel": r.channel,
            "published_at": _naive(r.published_at), "topic": r.topic_primary, "kind": r.mention_kind or "implicit"}
           for r in cand]
    eps = [{"id": r.id, "entity_key": r.author_entity,
            "parent_external_id": (r.parent_external_id or "").strip() or None,
            "thread_id": (r.thread_id or "").strip() or None, "channel": r.channel,
            "published_at": _naive(r.published_at), "mentions": extract_mentions(r.text)} for r in posts]
    responses = match_responses(ils, eps)
    reiter = find_reiterations(ils)
    post_at = {p["id"]: p["published_at"] for p in eps}

    db.query(Interlocution).filter(Interlocution.project_id == project_id).delete(synchronize_session=False)
    by_mention: dict[int, Interlocution] = {}
    for il in ils:
        resp = responses.get(il["id"])
        resp_at = post_at.get(resp[0]) if resp else None
        row = Interlocution(
            project_id=project_id, mention_id=il["id"], entity_key=il["entity_key"], kind=il["kind"],
            opened_at=il["published_at"], response_mention_id=resp[0] if resp else None, response_at=resp_at,
            response_minutes=round((resp_at - il["published_at"]).total_seconds() / 60, 1)
            if resp and resp_at and il["published_at"] else None,
            match_method=resp[1] if resp else "none")
        db.add(row)
        by_mention[il["id"]] = row
    db.flush()
    for cur, prev in reiter.items():
        by_mention[cur].reiteration_of = by_mention[prev].id
    db.commit()
    if job is not None:
        job["done"] = job["total"] = len(ils)
    return len(ils)
