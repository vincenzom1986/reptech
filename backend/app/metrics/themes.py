from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from itertools import combinations

from app.metrics.aggregate import _bucket_sentiment, _num, interactions
from app.metrics.insights import week_start, normalize_media_type, word_cloud, is_noise_post

_WEAK_DEFAULTS = {"max_share": 0.05, "growth_threshold": 50, "neg_threshold": -0.4, "focus": "emergent"}


def _weak_cfg(config: dict) -> dict:
    raw = config.get("weak_signal") or {}
    return {**_WEAK_DEFAULTS, **{k: raw[k] for k in _WEAK_DEFAULTS if k in raw}}


def _top_quartile(values: list[float]) -> float | None:
    vals = [v for v in values if v]
    if len(vals) < 4:
        return None
    return statistics.quantiles(sorted(vals), n=4)[2]


def _weak_signal(m: dict, prev_vol: int | None, eng_q: float | None, ws: dict) -> dict:
    if m["share"] >= ws["max_share"]:
        return {"is": False, "reasons": []}
    reasons: list[str] = []
    if prev_vol is not None:
        if prev_vol == 0 and m["volume"] > 0:
            reasons.append("emerging")
        elif (m["delta_volume_pct"] or 0) > ws["growth_threshold"]:
            reasons.append("emerging")
    ss = m["sentiment_score"]
    if ss is not None and ss < ws["neg_threshold"]:
        reasons.append("very_negative")
    if eng_q is not None and m["engagement_avg"] >= eng_q and m["engagement_avg"] > 0:
        reasons.append("high_engagement")
    return {"is": bool(reasons), "reasons": reasons}


def _compile_matchers(taxonomy: list[dict]) -> list[tuple[str, re.Pattern]]:
    matchers: list[tuple[str, re.Pattern]] = []
    for t in taxonomy:
        kws = [re.escape(k) for k in t.get("keywords", []) if k]
        if not kws:
            continue
        pat = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(kws), re.IGNORECASE | re.UNICODE)
        matchers.append((t["id"], pat))
    return matchers


def text_signature(text: str | None) -> str:
    """md5 of the stripped+lowercased text: the key diversity counts distinct texts by.
    Stored per row (mentions.text_sig) so /themes never has to fetch `text`."""
    import hashlib
    return hashlib.md5(((text or "").strip().lower()).encode("utf-8")).hexdigest()


def _text_key(r: dict) -> str:
    sig = r.get("text_sig")
    return sig if sig else text_signature(r.get("text"))


def assign_themes(rows: list[dict], taxonomy: list[dict]) -> tuple[dict[str, list[dict]], int]:
    matchers = _compile_matchers(taxonomy)
    by_theme: dict[str, list[dict]] = {t["id"]: [] for t in taxonomy}
    classified = 0
    for r in rows:
        text = r.get("text") or ""
        matched = [tid for tid, pat in matchers if pat.search(text)]
        if matched:
            classified += 1
            for tid in matched:
                by_theme[tid].append(r)
    return by_theme, classified


def _theme_metrics(theme: dict, theme_rows: list[dict], classified: int,
                   include_diversity: bool = True) -> dict:
    pos = neg = neu = 0
    sent_sum = 0.0
    sent_cnt = 0
    reach_sum = eng_sum = 0.0
    channels: Counter = Counter()
    weeks: dict[str, int] = defaultdict(int)
    for r in theme_rows:
        b = _bucket_sentiment(r.get("sentiment"))
        if b == "positive":
            pos += 1
        elif b == "negative":
            neg += 1
        elif b == "neutral":
            neu += 1
        s = r.get("sentiment")
        if s is not None:
            sent_sum += float(s)
            sent_cnt += 1
        reach_sum += _num(r.get("reach"))
        eng_sum += _num(r.get("engagement"))
        ch = r.get("channel")
        if ch:
            channels[ch] += 1
        pub = r.get("published_at")
        if pub:
            weeks[week_start(pub)] += 1
    volume = len(theme_rows)

    # Calculate diversity metrics (dieta text: solo se richiesto — momentum non ne ha bisogno
    # e le sue righe non portano "text" quando fetchate con _MOMENTUM_COLUMNS)
    low_div = False
    reason = ""
    if include_diversity:
        distinct_texts = len({_text_key(r) for r in theme_rows})
        distinct_authors = len({(r.get("author_handle") or "") for r in theme_rows if r.get("author_handle")})
        if volume >= 20:
            tr = distinct_texts / volume
            ar = distinct_authors / volume if volume else 1.0
            # News corpora have few authors by nature (outlets): on Test01 the ratio ranges
            # 0.05-0.29 and a 0.20 threshold flagged 10 themes out of 12. 0.07 keeps only
            # the affiliate-style networks (casino/crypto promo).
            if tr < 0.30 or ar < 0.07:
                low_div = True
                reason = "frasi ripetute" if tr < 0.30 else "pochi autori"

    return {
        "id": theme["id"], "name": theme["name"], "description": theme.get("description", ""),
        "volume": volume,
        "share": round(volume / classified, 4) if classified else 0.0,
        "sentiment": {"pos": pos, "neu": neu, "neg": neg},
        "sentiment_score": round(sent_sum / sent_cnt, 4) if sent_cnt else None,
        "delta_volume_pct": None,
        "trend": [{"week_start": w, "volume": v} for w, v in sorted(weeks.items())],
        "reach_sum": round(reach_sum),
        "engagement_avg": round(eng_sum / volume, 2) if volume else 0.0,
        "top_channel": channels.most_common(1)[0][0] if channels else None,
        "low_diversity": low_div,
        "diversity_reason": reason,
    }


def _delta_pct(cur: int, prev: int | None) -> int | None:
    if prev is None or prev <= 0:
        return None
    return round((cur - prev) / prev * 100)


def _match(rows: list[dict], taxonomy: list[dict],
           assignments: dict[int, list[str]] | None):
    """Fast-path dalla tabella materializzata quando disponibile e le righe
    portano l'id; altrimenti oracolo live. Stesso shape/oggetti/ordine."""
    if assignments is not None and all("id" in r for r in rows):
        from app.metrics.theme_store import assign_from_store  # import locale: evita ciclo theme_store->themes
        return assign_from_store(rows, taxonomy, assignments)
    return assign_themes(rows, taxonomy)


def _explain(by_theme: dict[str, list[dict]], taxonomy: list[dict], total: int, classified: int,
             themes: list[dict]) -> dict:
    """Campi che spiegano i temi, calcolati da by_theme già in memoria (nessuna query):
    parole chiave, quota sul totale, sovrapposizione con altri temi e riepilogo di pagina.
    Stessa semantica di theme_network (una riga sta in più by_theme: identità dell'oggetto)."""
    row_themes: dict[int, set] = defaultdict(set)
    for tid, rws in by_theme.items():
        for r in rws:
            row_themes[id(r)].add(tid)
    name_by_id = {t["id"]: t["name"] for t in taxonomy}
    kw_by_id = {t["id"]: [k for k in t.get("keywords", []) if k] for t in taxonomy}
    multi_total = sum(1 for ts in row_themes.values() if len(ts) >= 2)
    for m in themes:
        tid = m["id"]
        trows = by_theme.get(tid, [])
        shared: Counter = Counter()
        multi = 0
        for r in trows:
            others = row_themes[id(r)] - {tid}
            if others:
                multi += 1
                shared.update(others)
        top = sorted(shared.items(), key=lambda kv: (-kv[1], kv[0]))[:2]
        m["keywords"] = kw_by_id.get(tid, [])
        m["share_of_total"] = round(m["volume"] / total, 4) if total else 0.0
        m["overlap"] = {
            "multi": multi,
            "multi_pct": round(multi / m["volume"] * 100, 1) if m["volume"] else 0.0,
            "with": [{"id": o, "name": name_by_id.get(o, o), "count": c} for o, c in top],
        }
    return {
        "themes_with_posts": sum(1 for m in themes if m["volume"] > 0),
        "classified": classified,
        "unclassified": total - classified,
        "total": total,
        "covered_pct": round(classified / total * 100, 1) if total else 0.0,
        "unclassified_pct": round((total - classified) / total * 100, 1) if total else 0.0,
        "multi_theme": multi_total,
        "multi_pct": round(multi_total / classified * 100, 1) if classified else 0.0,
    }


def theme_breakdown(rows: list[dict], prev_rows: list[dict] | None, taxonomy: list[dict], config: dict,
                    assignments: dict[int, list[str]] | None = None,
                    include_diversity: bool = True, explain: bool = False) -> dict:
    by_theme, classified = _match(rows, taxonomy, assignments)
    prev_by_theme = _match(prev_rows, taxonomy, assignments)[0] if prev_rows is not None else None
    ws = _weak_cfg(config)
    rows_built: list[tuple[dict, int | None]] = []
    for t in taxonomy:
        m = _theme_metrics(t, by_theme[t["id"]], classified, include_diversity=include_diversity)
        prev_vol = len(prev_by_theme[t["id"]]) if prev_by_theme is not None else None
        m["delta_volume_pct"] = _delta_pct(m["volume"], prev_vol)
        rows_built.append((m, prev_vol))
    eng_q = _top_quartile([m["engagement_avg"] for m, _ in rows_built])
    for m, prev_vol in rows_built:
        m["weak_signal"] = _weak_signal(m, prev_vol, eng_q, ws)
    themes = [m for m, _ in rows_built]
    themes.sort(key=lambda m: -m["volume"])
    out = {
        "themes": themes,
        "classified": classified,
        "unclassified": len(rows) - classified,
        "total": len(rows),
    }
    if explain:
        out["summary"] = _explain(by_theme, taxonomy, len(rows), classified, themes)
    return out


def mentions_for_theme(rows: list[dict], theme: dict) -> list[dict]:
    """Righe il cui `text` matcha le keyword del tema (stesso match word-boundary di assign_themes)."""
    matchers = _compile_matchers([theme])
    if not matchers:
        return []
    _, pat = matchers[0]
    return [r for r in rows if pat.search(r.get("text") or "")]


def theme_movers(breakdown: dict, top_n: int = 5) -> dict:
    """Temi in crescita/calo dall'output di theme_breakdown (delta_volume_pct già calcolato).
    Esclude i temi con delta_volume_pct None (prev assente/base zero) e con delta == 0."""
    scored = [t for t in breakdown.get("themes", []) if t.get("delta_volume_pct") is not None]

    def view(t):
        return {"id": t.get("id"), "name": t.get("name"), "volume": t.get("volume"),
                "delta_volume_pct": t.get("delta_volume_pct"),
                "sentiment_score": t.get("sentiment_score")}

    rising = sorted([t for t in scored if t["delta_volume_pct"] > 0],
                    key=lambda t: -t["delta_volume_pct"])[:top_n]
    falling = sorted([t for t in scored if t["delta_volume_pct"] < 0],
                     key=lambda t: t["delta_volume_pct"])[:top_n]
    return {"rising": [view(t) for t in rising], "falling": [view(t) for t in falling]}


def theme_network(rows: list[dict], taxonomy: list[dict], name_by_id: dict, min_weight: int = 1, include_subnodes: bool = True,
                  assignments: dict[int, list[str]] | None = None) -> dict:
    by_theme, classified = _match(rows, taxonomy, assignments)
    # set di temi per mention via identità dell'oggetto riga (una riga sta in più by_theme)
    row_themes: dict[int, set] = defaultdict(set)
    for tid, rws in by_theme.items():
        for r in rws:
            row_themes[id(r)].add(tid)
    nodes = []
    for t in taxonomy:
        tid = t["id"]
        trows = by_theme.get(tid, [])
        if not trows:
            continue
        sents = [float(r["sentiment"]) for r in trows if r.get("sentiment") is not None]
        media_c = Counter(normalize_media_type(r.get("media_type")) for r in trows)
        pt_c = Counter((r.get("post_type") or "").strip() or "unknown" for r in trows)
        nodes.append({
            "id": tid,
            "name": name_by_id.get(tid, tid),
            "volume": len(trows),
            "reach": round(sum(_num(r.get("reach")) for r in trows)),
            "sentiment_score": round(sum(sents) / len(sents), 3) if sents else None,
            "media": [{"label": k, "count": v} for k, v in media_c.most_common(3)],
            "post_types": [{"type": k, "count": v} for k, v in pt_c.most_common(3)],
        })
    node_ids = {n["id"] for n in nodes}
    weights: Counter = Counter()
    multi = 0
    for tset in row_themes.values():
        if len(tset) >= 2:
            multi += 1
            for a, b in combinations(sorted(tset), 2):
                weights[(a, b)] += 1
    edges = [{"source": a, "target": b, "weight": w}
             for (a, b), w in weights.items() if w >= min_weight]
    edges.sort(key=lambda e: (-e["weight"], e["source"], e["target"]))
    connected = {e["source"] for e in edges} | {e["target"] for e in edges}
    isolated = sorted(nid for nid in node_ids if nid not in connected)
    stats = {
        "classified": classified,
        "multi_theme": multi,
        "cross_theme_pct": round(multi / classified * 100, 1) if classified else 0.0,
        "isolated": isolated,
    }
    subnodes = []
    subedges = []
    if include_subnodes:
        for t in taxonomy:
            tid = t["id"]
            trows = by_theme.get(tid, [])
            if not trows:
                continue
            for kw in t.get("keywords", []):
                if not kw:
                    continue
                pat = re.compile(r"(?<!\w)(?:%s)(?!\w)" % re.escape(kw), re.IGNORECASE | re.UNICODE)
                vol = sum(1 for r in trows if pat.search(r.get("text") or ""))
                if vol > 0:
                    sid = f"{tid}::{kw}"
                    subnodes.append({"id": sid, "theme_id": tid, "label": kw, "volume": vol})
                    subedges.append({"source": tid, "target": sid})
        subnodes.sort(key=lambda s: (s["theme_id"], -s["volume"], s["label"]))
    return {"nodes": nodes, "edges": edges, "stats": stats, "subnodes": subnodes, "subedges": subedges}


def peak_detail(rows: list[dict], taxonomy, name_by_id,
                assignments: dict[int, list[str]] | None = None) -> dict:
    """top_post (ranked by interactions) + tema dominante + sottotema keyword + n_posts.
    Ritorna {"top_post": {...}|None, "theme": str|None, "subtheme": str|None, "n_posts": int}."""
    if not rows:
        return {"top_post": None, "theme": None, "subtheme": None, "n_posts": 0}
    total = round(sum(interactions(r) for r in rows))
    clean = [r for r in rows if not is_noise_post(r)]
    top = max(clean or rows, key=lambda r: interactions(r))
    top_int = round(interactions(top))
    top_post = {
        "author_handle": top.get("author_handle") or "(sconosciuto)",
        "text": (top.get("text") or "")[:140],
        "url": top.get("url"),
        "interactions": top_int,
        "share_pct": round(top_int / total * 100, 1) if total else 0.0,
        "media_type": normalize_media_type(top.get("media_type")),
    }
    theme = None
    subtheme = None
    if taxonomy:
        by_theme, _ = _match(rows, taxonomy, assignments)
        best = max(by_theme, key=lambda tid: len(by_theme[tid])) if by_theme else None
        if best is not None and by_theme.get(best):
            theme = name_by_id.get(best, best)
            t = next((x for x in taxonomy if x["id"] == best), None)
            trows = by_theme[best]
            best_cnt = 0
            for kw in (t.get("keywords") or []) if t else []:
                if not kw:
                    continue
                pat = re.compile(r"(?<!\w)(?:%s)(?!\w)" % re.escape(kw), re.IGNORECASE | re.UNICODE)
                c = sum(1 for r in trows if pat.search(r.get("text") or ""))
                if c > best_cnt:
                    best_cnt = c
                    subtheme = kw
    if theme is None:
        wc = word_cloud(rows, top_n=1)
        theme = wc[0]["term"] if wc else None
    return {"top_post": top_post, "theme": theme, "subtheme": subtheme, "n_posts": len(rows)}


def interaction_peak(rows: list[dict], taxonomy, name_by_id,
                     assignments: dict[int, list[str]] | None = None) -> dict:
    if not rows:
        return {"total": 0, "likes": 0, "comments": 0, "shares": 0, "top_post": None, "theme": None, "subtheme": None, "n_posts": 0}
    likes = round(sum(_num(r.get("likes")) for r in rows))
    comments = round(sum(_num(r.get("comments")) for r in rows))
    shares = round(sum(_num(r.get("shares")) for r in rows))
    total = round(sum(interactions(r) for r in rows))
    d = peak_detail(rows, taxonomy, name_by_id, assignments=assignments)
    return {"total": total, "likes": likes, "comments": comments, "shares": shares,
            "top_post": d["top_post"], "theme": d["theme"], "subtheme": d["subtheme"], "n_posts": d["n_posts"]}
