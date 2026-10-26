"""
Pure backfill helpers — importati sia dalla migrazione Alembic sia dai test.
Nessuna dipendenza da Alembic op; prendono solo una connessione DBAPI/SA-core.
"""
from sqlalchemy import text, bindparam


def backfill_enrichment_from_raw(conn) -> int:
    """Popola spam/influencer_score/domain/gender dal raw (alias-aware), solo dove NULL. Idempotente."""
    import json
    from app.ingest.mapping import FIELD_ALIASES
    from app.ingest.mapping import _match_normalize
    from app.ingest.normalize import coerce_value

    fields = ("spam", "influencer_score", "domain", "gender")
    # alias normalizzati -> campo
    alias_to_field = {}
    for f in fields:
        for a in FIELD_ALIASES.get(f, set()):
            alias_to_field[a] = f

    rows = conn.execute(text(
        "SELECT id, raw FROM mentions WHERE raw IS NOT NULL AND "
        "(spam IS NULL AND influencer_score IS NULL AND domain IS NULL AND gender IS NULL)"
    )).fetchall()
    updated = 0
    for mid, raw in rows:
        try:
            data = raw if isinstance(raw, dict) else json.loads(raw)
        except (TypeError, ValueError):
            continue
        vals = {f: None for f in fields}
        for k, v in data.items():
            f = alias_to_field.get(_match_normalize(k))
            if f and vals[f] is None:
                vals[f] = coerce_value(f, v)
        if any(vals[f] is not None for f in fields):
            conn.execute(text(
                "UPDATE mentions SET spam=:s, influencer_score=:i, domain=:d, gender=:g WHERE id=:id"
            ), {"s": vals["spam"], "i": vals["influencer_score"], "d": vals["domain"], "g": vals["gender"], "id": mid})
            updated += 1
    return updated


_BW_METRIC_FIELDS = ("reach", "author_followers", "likes", "comments", "shares", "views")


def backfill_bw_metrics_from_raw(conn) -> int:
    """Ricalcola reach/follower/interazioni delle mention scaricate dalle API Brandwatch
    a partire dal raw salvato. Idempotente: il valore dipende solo dal raw."""
    import json
    from app.ingest.sources.brandwatch import normalize_bw_mention

    # Keyset batches: the raw payloads are large, loading them all at once exhausts memory.
    select_batch = text(
        "SELECT m.id, m.raw FROM mentions m JOIN datasets d ON d.id = m.dataset_id "
        "WHERE d.filename LIKE 'brandwatch:%' AND m.raw IS NOT NULL AND m.id > :last "
        "ORDER BY m.id LIMIT :size"
    )
    update_row = text(
        "UPDATE mentions SET reach=:reach, author_followers=:author_followers, likes=:likes, "
        "comments=:comments, shares=:shares, views=:views WHERE id=:id"
    )
    updated = 0
    last_id = 0
    while True:
        rows = conn.execute(select_batch, {"last": last_id, "size": 1000}).fetchall()
        if not rows:
            return updated
        for mid, raw in rows:
            last_id = mid
            try:
                data = raw if isinstance(raw, dict) else json.loads(raw)
            except (TypeError, ValueError):
                continue
            try:
                rec = normalize_bw_mention(data)
            except Exception:  # noqa: BLE001 - one malformed payload must not abort the upgrade
                continue
            params = {f: rec.get(f) for f in _BW_METRIC_FIELDS}
            if all(v is None for v in params.values()):
                continue
            params["id"] = mid
            conn.execute(update_row, params)
            updated += 1


def backfill_bw_published_from_guid(conn) -> int:
    """Date the Brandwatch tweets that have no `published_at`, decoding the tweet id (`raw.guid`).

    Only rows with `published_at IS NULL` on twitter pages of API-pulled datasets are touched, so it is
    idempotent. The day-level store (`metrics_daily`) was built before those dates existed, so its marker
    is cleared for the affected projects (it rebuilds itself)."""
    import json
    from app.ingest.sources.brandwatch import published_from_twitter_guid

    select_batch = text(
        "SELECT m.id, m.project_id, m.raw FROM mentions m JOIN datasets d ON d.id = m.dataset_id "
        "WHERE d.filename LIKE 'brandwatch:%' AND m.published_at IS NULL AND m.raw IS NOT NULL AND m.id > :last "
        "ORDER BY m.id LIMIT :size"
    )
    update_row = text("UPDATE mentions SET published_at=:published_at WHERE id=:id AND published_at IS NULL")
    updated = 0
    last_id = 0
    projects: set[int] = set()
    while True:
        rows = conn.execute(select_batch, {"last": last_id, "size": 1000}).fetchall()
        if not rows:
            break
        for mid, project_id, raw in rows:
            last_id = mid
            try:
                data = raw if isinstance(raw, dict) else json.loads(raw)
            except (TypeError, ValueError):
                continue
            if not isinstance(data, dict) or data.get("pageType") != "twitter":
                continue
            published_at = published_from_twitter_guid(data.get("guid"))
            if published_at is None:
                continue
            conn.execute(update_row, {"published_at": published_at, "id": mid})
            projects.add(project_id)
            updated += 1
    for project_id in projects:
        conn.execute(text("UPDATE index_config SET metrics_daily_ver = NULL WHERE project_id = :p"), {"p": project_id})
    return updated


def backfill_dataset_source_tool(conn) -> dict[str, int]:
    """Valorizza `datasets.source_tool` dove e' NULL: pull API Brandwatch dal filename,
    altrimenti dedotto dalle chiavi del raw della prima mention. Un dataset alla volta."""
    import json
    from app.ingest.source_detect import detect_source_tool

    counts: dict[str, int] = {}
    datasets = conn.execute(text(
        "SELECT id, filename FROM datasets WHERE source_tool IS NULL ORDER BY id"
    )).fetchall()
    for ds_id, filename in datasets:
        tool = "brandwatch" if (filename or "").startswith("brandwatch:") else None
        if tool is None:
            row = conn.execute(text(
                "SELECT raw FROM mentions WHERE dataset_id = :d AND raw IS NOT NULL ORDER BY id LIMIT 1"
            ), {"d": ds_id}).fetchone()
            if row is None:
                continue
            raw = row[0]
            try:
                data = raw if isinstance(raw, dict) else json.loads(raw)
            except (TypeError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            tool = detect_source_tool(data.keys())
        if tool is None:
            continue
        conn.execute(text("UPDATE datasets SET source_tool = :t WHERE id = :d"), {"t": tool, "d": ds_id})
        counts[tool] = counts.get(tool, 0) + 1
    # the export reads the per-mention column: inherit the dataset's tool where the row has none
    conn.execute(text(
        "UPDATE mentions SET source_tool = (SELECT d.source_tool FROM datasets d WHERE d.id = mentions.dataset_id) "
        "WHERE source_tool IS NULL AND dataset_id IN (SELECT id FROM datasets WHERE source_tool IS NOT NULL)"
    ))
    return counts


def backfill_text_sig(conn, batch: int = 2000) -> int:
    """Popola mentions.text_sig (md5 di strip+lower(text)) dove manca, a blocchi keyset."""
    from app.metrics.themes import text_signature

    select_batch = text("SELECT id, text FROM mentions WHERE text_sig IS NULL AND id > :last ORDER BY id LIMIT :n")
    update_row = text("UPDATE mentions SET text_sig=:sig WHERE id=:id")
    updated, last_id = 0, 0
    while True:
        rows = conn.execute(select_batch, {"last": last_id, "n": batch}).fetchall()
        if not rows:
            return updated
        for mid, txt in rows:
            last_id = mid
            conn.execute(update_row, {"sig": text_signature(txt), "id": mid})
            updated += 1


def backfill_is_duplicate(conn, min_cluster: int = 5) -> int:
    from app.metrics.dedup import mark_duplicates
    pids = [r[0] for r in conn.execute(text("SELECT id FROM projects")).fetchall()]
    total = 0
    conn.execute(text("UPDATE mentions SET is_duplicate = false"))
    for pid in pids:
        rows = [{"id": r[0], "author_handle": r[1], "text": r[2]} for r in conn.execute(
            text("SELECT id, author_handle, text FROM mentions WHERE project_id=:p"), {"p": pid}).fetchall()]
        dup = mark_duplicates(rows, min_cluster=min_cluster)
        for mid in dup:
            conn.execute(text("UPDATE mentions SET is_duplicate = true WHERE id=:i"), {"i": mid})
        total += len(dup)
    return total


def backfill_dup_cluster_key(conn) -> int:
    """Popola dup_cluster_key per tutte le mention esistenti (unico full-scan del text, una-tantum).
    Idempotente: ricalcolo deterministico via l'helper. Ritorna il numero di righe aggiornate."""
    from app.metrics.dedup import dup_cluster_key
    rows = conn.execute(
        text("SELECT id, author_handle, text FROM mentions")).fetchall()
    n = 0
    for mid, author, txt in rows:
        conn.execute(text("UPDATE mentions SET dup_cluster_key=:k WHERE id=:i"),
                     {"k": dup_cluster_key(author, txt), "i": mid})
        n += 1
    return n


def backfill_estimated_age(conn) -> int:
    """Popola estimated_age_band/age_confidence per gli autori sui canali social (per-autore,
    canale dominante + testo aggregato). Idempotente (ricalcolo deterministico). Ritorna righe aggiornate."""
    from app.metrics.age import SOCIAL_CHANNELS, estimate_age_for_author
    rows = conn.execute(text(
        "SELECT id, project_id, author_handle, channel, text FROM mentions "
        "WHERE author_handle IS NOT NULL AND LOWER(channel) IN :ch "
        "AND spam IS NOT TRUE AND is_duplicate IS NOT TRUE"
    ).bindparams(bindparam("ch", expanding=True)), {"ch": tuple(SOCIAL_CHANNELS)}).fetchall()
    by_author: dict[tuple, list] = {}
    for mid, pid, author, channel, txt in rows:
        by_author.setdefault((pid, author), []).append((mid, channel, txt))
    n = 0
    for _, arows in by_author.items():
        band, conf = estimate_age_for_author([(c, t) for _, c, t in arows])
        for mid, _, _ in arows:
            conn.execute(text("UPDATE mentions SET estimated_age_band=:b, age_confidence=:c, "
                              "age_source=:s WHERE id=:i"),
                         {"b": band, "c": conf, "s": "heuristic" if band is not None else None, "i": mid})
            n += 1
    return n


def backfill_internal_org(conn, hash_password) -> int:
    """
    Crea l'org 'Internal', assegna tutti i record orfani a quell'org
    e ritorna l'org_id creato.

    Parametri
    ----------
    conn          : connessione SQLAlchemy Core (op.get_bind() o engine.connect())
    hash_password : callable str->str (es. bcrypt.hash) — non usato qui,
                    presente per firma uniforme con la migrazione
    """
    org_id = conn.execute(
        text("INSERT INTO organizations (name) VALUES ('Internal') RETURNING id")
    ).scalar()
    for tbl in ("projects", "mapping_templates", "provider_keys"):
        conn.execute(
            text(f"UPDATE {tbl} SET org_id=:o WHERE org_id IS NULL"),
            {"o": org_id},
        )
    return org_id


def backfill_thread_fields_from_raw(conn) -> int:
    """Post vs reply and thread fields (post_type/thread_id/thread_url/thread_author) of the Brandwatch
    mentions, from the raw payload (`threadEntryType`, `threadId`, `threadURL`, `threadAuthor`).

    Keyset batches of 1000 (raw payloads are large). Only empty columns are filled (post_type also
    when 'unknown'), so a second run updates nothing; an article (media pageType) becomes "news",
    never "post". A thread id "0" (Brandwatch: "no thread") is cleared. RepTech projects
    (`projects.kind = 'reptech'`) are never touched: they rebuild their own threads.
    Panel caches live in the app process and start empty after the restart that runs the
    migration; `metrics_daily` does not depend on these columns."""
    import json
    from app.ingest.threads import thread_fields_from_raw

    conn.execute(text(
        "UPDATE mentions SET thread_id = NULL WHERE thread_id IN ('0', '') AND project_id IN "
        "(SELECT id FROM projects WHERE COALESCE(kind, 'listening') <> 'reptech')"
    ))
    select_batch = text(
        "SELECT m.id, m.raw, m.post_type, m.thread_id, m.thread_url, m.thread_author "
        "FROM mentions m JOIN projects p ON p.id = m.project_id "
        "LEFT JOIN datasets d ON d.id = m.dataset_id "
        "WHERE m.raw IS NOT NULL AND m.id > :last AND COALESCE(p.kind, 'listening') <> 'reptech' "
        "AND (m.source_tool = 'brandwatch' OR d.filename LIKE 'brandwatch:%') "
        "ORDER BY m.id LIMIT :size"
    )
    update_row = text(
        "UPDATE mentions SET post_type=:post_type, thread_id=:thread_id, thread_url=:thread_url, "
        "thread_author=:thread_author WHERE id=:id"
    )
    updated = 0
    last_id = 0
    while True:
        rows = conn.execute(select_batch, {"last": last_id, "size": 1000}).fetchall()
        if not rows:
            return updated
        for mid, raw, post_type, thread_id, thread_url, thread_author in rows:
            last_id = mid
            try:
                data = raw if isinstance(raw, dict) else json.loads(raw)
            except (TypeError, ValueError):
                continue
            try:
                found = thread_fields_from_raw(data)
            except Exception:  # noqa: BLE001 - one malformed payload must not abort the upgrade
                continue
            new = {
                "post_type": found["post_type"] if post_type in (None, "", "unknown") and found["post_type"] else post_type,
                "thread_id": thread_id or found["thread_id"],
                "thread_url": thread_url or found["thread_url"],
                "thread_author": thread_author or found["thread_author"],
            }
            if new == {"post_type": post_type, "thread_id": thread_id,
                       "thread_url": thread_url, "thread_author": thread_author}:
                continue
            conn.execute(update_row, {**new, "id": mid})
            updated += 1
