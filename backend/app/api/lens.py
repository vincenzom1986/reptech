"""VeraLab-style endpoints: compact rows (no text) + hydrated posts for the side drawer."""
from __future__ import annotations

import json
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.api.analytics import _get_or_seed_config, _panel_cache_key, _require_project
from app.api.deps import AuthCtx, get_current_user
from app.db import get_db
from app.metrics import graph_cache
from app.metrics.brand_store import load_brand_ids
from app.ingest.threads import norm_account
from app.metrics.lens import (UNKNOWN_CHANNEL, account_key, build_row, clean_author, is_reply, safe_url,
                              sentiment_bucket, thread_key, thread_owner)
from app.metrics.sql_summary import _INTERACTIONS, _load_taxonomy, _summary_where, _utc_day_expr
from app.metrics.theme_store import load_theme_assignments, rebuild_in_progress
from app.models import Mention

router = APIRouter(tags=["lens"])

_TOP_PARENTS = 300
_TOP_OWNERS = 40
_MAX_POST_IDS = 300
_BATCH = 5000


class PostsBody(BaseModel):
    ids: list[int]


def _theme_map(db: Session, project_id: int) -> tuple[dict[int, list[str]], list[str], bool]:
    """({mention_id: [theme names]}, all theme names, rebuilding) from the materialized store.
    During a background rebuild it does not wait for the job: no assignments yet (rebuilding=True)."""
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    if not taxonomy:
        return {}, [], False
    names = [t.get("name", t["id"]) for t in taxonomy]
    if rebuild_in_progress(db, project_id):
        return {}, names, True
    assignments = load_theme_assignments(db, project_id) or {}
    mapped = {mid: [name_by_id.get(t, t) for t in tids] for mid, tids in assignments.items()}
    return mapped, names, False


def _brand_map(db: Session, project_id: int, config: dict) -> tuple[dict[int, list[str]], list[str]]:
    """({mention_id: [brand names]}, tracked brand names) from the mention_brand store."""
    entries = [b for b in (config.get("tracked_brands") or []) if isinstance(b, dict) and b.get("name")]
    out: dict[int, list[str]] = {}
    for b in entries:
        for mid in load_brand_ids(db, project_id, str(b["name"]).strip().lower()):
            out.setdefault(mid, []).append(b["name"])
    return out, [b["name"] for b in entries]


def _url_variants(url: str) -> list[str]:
    base = url.rstrip("/")
    return [base, base + "/"] if base else []


def _resolve_parents(db: Session, project_id: int, keys: list[str], limit: int,
                     threads: dict[str, dict] | None = None,
                     ext_keys: set[str] | None = None) -> dict[str, dict]:
    """Parent post of each thread key (text read ONLY for these few rows): by external_id for the
    keys that come from parent_external_id (ext_keys; default all keys), by url == thread url for
    the others (a Brandwatch thread id is not an external id: different id spaces).
    threads: {key: {"url": thread url, "owner": owner display}}; a thread whose post is not in the
    dataset is still returned with its owner and link."""
    if not keys:
        return {}
    threads = threads or {}
    ext = [k for k in keys if ext_keys is None or k in ext_keys]
    found: dict[str, tuple] = {}
    if ext:
        rows = db.execute(
            select(Mention.external_id, Mention.author_handle, func.substr(Mention.text, 1, limit), Mention.url)
            .where(Mention.project_id == project_id, Mention.external_id.in_(ext))
            .order_by(Mention.id)
        ).all()
        for ext_id, author, txt, url in rows:
            found.setdefault(ext_id, (author, txt, url))
    by_url: dict[str, list[str]] = {}
    for k in keys:
        u = (threads.get(k) or {}).get("url") or ""
        if k not in found and u:
            for v in _url_variants(u):
                by_url.setdefault(v, []).append(k)
    if by_url:
        rows = db.execute(
            select(Mention.url, Mention.author_handle, func.substr(Mention.text, 1, limit))
            .where(Mention.project_id == project_id, Mention.url.in_(list(by_url)),
                   or_(Mention.post_type.is_(None), Mention.post_type != "reply"))
            .order_by(Mention.id)
        ).all()
        for url, author, txt in rows:
            for k in by_url.get(url, []):
                found.setdefault(k, (author, txt, url))
    out: dict[str, dict] = {}
    for k in keys:
        info = threads.get(k) or {}
        author, txt, url = found.get(k, (None, None, None))
        entry = {
            "a": info.get("owner") or clean_author(author),
            "x": txt or "",
            "u": safe_url(info.get("url")) or safe_url(url),
        }
        if k in found or entry["a"] or entry["u"]:
            out[k] = entry
    return out


def _owners(owner_variants: dict[str, Counter]) -> tuple[list[dict], dict[str, str]]:
    """Top thread owners [{k, n, c}] (n = most frequent spelling) + {key: display} for all owners."""
    display = {k: sorted(v.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] for k, v in owner_variants.items()}
    ranked = sorted(owner_variants.items(), key=lambda kv: (-sum(kv[1].values()), kv[0]))
    return [{"k": k, "n": display[k], "c": sum(v.values())} for k, v in ranked[:_TOP_OWNERS]], display


def own_accounts(config: dict) -> list[str]:
    out: list[str] = []
    for a in config.get("own_accounts") or []:
        k = norm_account(a) if isinstance(a, str) else ""
        if k and k not in out:
            out.append(k)
    return out


def _build_payload(db: Session, project_id: int, config: dict,
                   exclude_spam: bool, exclude_duplicates: bool) -> dict:
    themes_by, theme_names, themes_rebuilding = _theme_map(db, project_id)
    brands_by, brand_names = _brand_map(db, project_id, config)
    conds = _summary_where(project_id, None, None, None, exclude_spam, exclude_duplicates)
    # valid mentions without a publication date: kept out of the day-based rows, but counted honestly
    undated = db.execute(select(func.count()).select_from(Mention).where(*conds, Mention.published_at.is_(None))).scalar() or 0
    conds.append(Mention.published_at.isnot(None))
    stmt = select(
        Mention.id, _utc_day_expr(db).label("day"), Mention.channel, Mention.sentiment,
        Mention.author_handle, Mention.reach, _INTERACTIONS.label("inter"), Mention.domain,
        Mention.post_type, Mention.parent_external_id.label("parent"), Mention.url,
        Mention.thread_id, Mention.thread_url, Mention.thread_author,
    ).where(*conds).order_by(Mention.id)

    rows: list[dict] = []
    channels: set[str] = set()
    parent_counts: Counter = Counter()
    parent_keys: set[str] = set()        # thread keys that are a parent_external_id
    has_owned_replies = False            # some reply names its thread owner (Brandwatch threads)
    thread_url: dict[str, str] = {}      # thread key -> first thread url seen
    thread_ow: dict[str, str] = {}       # thread key -> first owner key seen
    owner_variants: dict[str, Counter] = {}
    first = last = None
    for r in db.execute(stmt.execution_options(yield_per=_BATCH)):
        row = build_row(r, themes_by.get(r.id, []), brands_by.get(r.id, []))
        rows.append(row)
        channels.add(row["p"])
        ow, ow_original = thread_owner(r)
        if ow:
            owner_variants.setdefault(ow, Counter())[ow_original] += 1
        if row["reply"] and (r.thread_author or "").strip():
            has_owned_replies = True
        tu = row["tu"]
        if tu:
            parent_counts[tu] += 1
            if (r.parent or "").strip():
                parent_keys.add(tu)
            if tu not in thread_url and r.thread_url:
                thread_url[tu] = r.thread_url
            if tu not in thread_ow and ow:
                thread_ow[tu] = ow
        d = row["d"]
        if first is None or d < first:
            first = d
        if last is None or d > last:
            last = d
    top = [k for k, _ in parent_counts.most_common(_TOP_PARENTS)]
    owners, owner_display = _owners(owner_variants)
    if not has_owned_replies:
        owners = []  # without thread owners it would only be an authors ranking in disguise
    threads = {k: {"url": thread_url.get(k, ""), "owner": owner_display.get(thread_ow.get(k, ""), "")} for k in top}
    out = {
        "rows": rows,
        "days": {"first": first, "last": last} if rows else None,
        "total": len(rows),
        "undated": int(undated),
        "themes": theme_names,
        "brands": brand_names,
        "channels": sorted(channels),
        "parents": _resolve_parents(db, project_id, top, 180, threads, parent_keys),
        "owners": owners,
        "own_accounts": own_accounts(config),
    }
    if themes_rebuilding:
        out["themes_rebuilding"] = True  # temi non ancora assegnati: risposta mai messa in cache
    return out


@router.get("/projects/{project_id}/lens/rows")
def lens_rows(
    project_id: int,
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> Response:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config or {}
    key = _panel_cache_key(db, "lens-rows", project_id, config, exclude_spam, exclude_duplicates)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        body = {**cached}["body"]
    else:
        payload = _build_payload(db, project_id, config, exclude_spam, exclude_duplicates)
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        if not payload.get("themes_rebuilding"):
            graph_cache.panels.put(key, {"body": body, "owners": payload["owners"]})
    return Response(content=body, media_type="application/json")


def _sql_owners(db: Session, project_id: int, exclude_spam: bool, exclude_duplicates: bool) -> list[dict]:
    """Same `owners` as the lens payload, from a GROUP BY on the raw owner handle (no rows loaded).
    The reply rule mirrors metrics.lens.is_reply; spellings are merged in Python (norm_account)."""
    conds = _summary_where(project_id, None, None, None, exclude_spam, exclude_duplicates)
    conds.append(Mention.published_at.isnot(None))
    blank = lambda col: func.coalesce(func.trim(col), "") == ""  # noqa: E731
    reply = or_(
        ~blank(Mention.parent_external_id),
        Mention.post_type == "reply",
        and_(~blank(Mention.thread_id), func.trim(Mention.thread_id) != "0",
             func.coalesce(Mention.post_type, "").in_(("", "unknown", "reply"))),
    )
    has_owned = db.execute(
        select(func.count()).select_from(Mention).where(*conds, reply, ~blank(Mention.thread_author))
    ).scalar() or 0
    if not has_owned:
        return []
    owner = case((reply, Mention.thread_author), else_=Mention.author_handle)
    variants: dict[str, Counter] = {}
    for raw, n in db.execute(select(owner, func.count()).where(*conds).group_by(owner)):
        original = (raw or "").strip()
        k = account_key(original)
        if k:
            variants.setdefault(k, Counter())[original] += int(n)
    return _owners(variants)[0]


@router.get("/projects/{project_id}/lens/owners")
def lens_owners(
    project_id: int,
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config or {}
    # the lens payload already holds them when it is cached
    rows_hit = graph_cache.panels.get(
        _panel_cache_key(db, "lens-rows", project_id, config, exclude_spam, exclude_duplicates))
    if rows_hit is not None and "owners" in rows_hit:
        return {"owners": list(rows_hit["owners"])}
    key = _panel_cache_key(db, "lens-owners", project_id, config, exclude_spam, exclude_duplicates)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {"owners": list(cached["owners"])}
    owners = _sql_owners(db, project_id, exclude_spam, exclude_duplicates)
    graph_cache.panels.put(key, {"owners": owners})
    return {"owners": owners}


@router.post("/projects/{project_id}/lens/posts")
def lens_posts(
    project_id: int,
    body: PostsBody,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> list[dict]:
    _require_project(db, project_id, ctx)
    if len(body.ids) > _MAX_POST_IDS:
        raise HTTPException(status_code=422, detail=f"Massimo {_MAX_POST_IDS} post per richiesta")
    ids = list(dict.fromkeys(body.ids))
    if not ids:
        return []
    config = _get_or_seed_config(db, project_id).config or {}
    rows = db.execute(
        select(
            Mention.id, _utc_day_expr(db).label("day"), Mention.channel, Mention.sentiment,
            Mention.author_handle, func.substr(Mention.text, 1, 600).label("txt"), Mention.reach,
            _INTERACTIONS.label("inter"), Mention.url, Mention.post_type,
            Mention.parent_external_id.label("parent"), Mention.thread_id, Mention.thread_url,
            Mention.thread_author,
        ).where(Mention.project_id == project_id, Mention.id.in_(ids))
    ).all()
    by_id = {r.id: r for r in rows}
    themes_by, _, _ = _theme_map(db, project_id)
    brands_by, _ = _brand_map(db, project_id, config)
    threads: dict[str, dict] = {}
    for r in rows:
        k = thread_key(r.parent, r.thread_id)
        if k and k not in threads:
            threads[k] = {"url": r.thread_url or "", "owner": clean_author(r.thread_author)}
        elif k and not threads[k]["url"] and r.thread_url:
            threads[k]["url"] = r.thread_url
    parent_keys = {thread_key(r.parent, None) for r in rows if (r.parent or "").strip()}
    parents = _resolve_parents(db, project_id, sorted(threads), 260, threads, parent_keys)
    out = []
    for mid in ids:
        r = by_id.get(mid)
        if r is None:
            continue
        reply = is_reply(r.post_type, r.parent, r.thread_id)
        key = thread_key(r.parent, r.thread_id)
        out.append({
            "id": r.id,
            "d": r.day or "",
            "p": (r.channel or "").strip() or UNKNOWN_CHANNEL,
            "a": clean_author(r.author_handle),
            "s": sentiment_bucket(r.sentiment),
            "sv": r.sentiment,
            "themes": themes_by.get(r.id, []),
            "brands": brands_by.get(r.id, []),
            "text": r.txt or "",
            "reach": int(r.reach or 0),
            "interactions": int(round(float(r.inter or 0))),
            "url": safe_url(r.url),
            "reply": reply,
            "parent": parents.get(key) if key else None,
            "owner": clean_author(r.thread_author) if reply else "",
            "thread_url": (safe_url(r.thread_url) if reply else ""),
        })
    return out
