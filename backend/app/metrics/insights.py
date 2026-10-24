from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta

from app.metrics.age import SOCIAL_CHANNELS
from app.metrics.aggregate import _bucket_sentiment, _num, interactions
from app.metrics.indices import normalize_series


_PLACEHOLDER_HANDLES = {
    "instagram user", "facebook user", "twitter user", "x user", "linkedin user",
    "youtube user", "tiktok user", "reddit user", "pinterest user", "anonymous", "(sconosciuto)",
    "service bot", "bot", "noreply", "no-reply", "no reply", "guest", "user", "utente", "unknown",
}
# Firme generiche di CMS/feed che non identificano una persona o una testata:
# "admin", "admin2", "Webkul Admin", "kynose_admin", "Redazione online", "editor, editor",
# "pointblog.net RSS feed", "Chili Wealth | News Feed". Il token deve essere isolato da
# altre lettere (lookaround), così "Staffetta", "EDITORI", "Adminata", "Rootless" restano autori.
_GENERIC_HANDLE_RE = re.compile(
    r"(?<![a-z])(admin|administrator|administrador|root|redazione|editor|staff|webmaster|newsroom|moderator)(?![a-z])"
    r"|(?<![a-z])(rss|news)\s*feed(?![a-z])",
)


def is_placeholder_handle(h: str | None) -> bool:
    key = (h or "").strip().lower()
    if not key or key in _PLACEHOLDER_HANDLES:
        return True
    return _GENERIC_HANDLE_RE.search(key) is not None


# Domini di spam (splog, SEO-spam, gioco non autorizzato): esclusi SOLO dalle classifiche,
# mai scritti nel DB come spam. Indizi: "non aams"/gacor/togel/viagra/pharma/porn/escort,
# etichette con 5+ cifre consecutive (sottodomini generati) e piattaforme di splog note.
# "casino"/"bet"/"poker" NON sono indizi: per un regolatore del gioco sono stampa legittima.
_SPAM_DOMAIN_RE = re.compile(
    r"non-?aams|nonaams|gacor|togel|viagra|pharma|porn|xxx|escort|\d{5,}",
)
_SPAM_HOST_SUFFIXES = (".onesmablog.com", ".pointblog.net")
# Solo marcatori di gioco NON autorizzato: "bonus"/"betway"/"casino" compaiono anche
# nella stampa di settore legittima (sport.it, jamma.it) e non sono indizi.
_SPAM_TEXT_RE = re.compile(r"non\s*aams|gacor|togel", re.IGNORECASE)
# Account predefiniti dei CMS (non "redazione"/"editor", che molte testate usano davvero).
_CMS_DEFAULT_RE = re.compile(r"^(admin|administrator|administrador|root)\d*$")


def is_cms_default_handle(h: str | None) -> bool:
    return _CMS_DEFAULT_RE.match((h or "").strip().lower()) is not None


def rank_domains(counts: dict[str, dict[str, int]], top_n: int) -> list[dict]:
    """counts: dominio (già strip) -> {"total", "cms"}. Esclude i domini spam e quelli
    firmati SOLO da account predefiniti del CMS (es. splog con tutti i post di "admin")."""
    out = [{"domain": d, "volume": c["total"]} for d, c in counts.items()
           if c["total"] > 0 and c["cms"] < c["total"] and not is_spam_domain(d)]
    out.sort(key=lambda x: (-x["volume"], x["domain"]))
    return out[:top_n]


def is_spam_domain(d: str | None) -> bool:
    host = (d or "").strip().lower()
    if not host:
        return False
    if host.endswith(_SPAM_HOST_SUFFIXES):
        return True
    return _SPAM_DOMAIN_RE.search(host) is not None


def is_noise_post(r: dict) -> bool:
    """Riga da tenere fuori dagli esempi e dalle classifiche di post: dominio spam,
    firma generica dell'autore o testo con indizi di spam."""
    if is_spam_domain(r.get("domain")) or is_placeholder_handle(r.get("author_handle")):
        return True
    return _SPAM_TEXT_RE.search(r.get("text") or "") is not None


def week_start(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    monday = d - timedelta(days=d.weekday())
    return monday.isoformat()


def weekly_volume(rows: list[dict]) -> list[dict]:
    acc: dict[str, int] = defaultdict(int)
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        acc[week_start(pub)] += 1
    return [{"week_start": w, "volume": v} for w, v in sorted(acc.items())]


def weekly_interactions(rows: list[dict]) -> list[dict]:
    acc: dict[str, float] = defaultdict(float)
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        acc[week_start(pub)] += interactions(r)
    return [{"week_start": w, "interactions": round(v)} for w, v in sorted(acc.items())]


def _peaks_from_weeks(weeks: dict, k: float, top_n: int = 3) -> list[dict]:
    ordered = sorted(weeks.items())
    if len(ordered) < 3:
        return []
    volumes = [b["volume"] for _, b in ordered]
    baseline = statistics.median(volumes)
    if baseline <= 0:
        return []
    candidates = []
    for i, (w, b) in enumerate(ordered):
        vol = b["volume"]
        prev_v = ordered[i - 1][1]["volume"] if i > 0 else 0
        next_v = ordered[i + 1][1]["volume"] if i < len(ordered) - 1 else 0
        if vol >= baseline * k and vol >= prev_v and vol >= next_v:
            candidates.append((w, b, vol))
    candidates.sort(key=lambda c: (-c[2], c[0]))
    top = sorted(candidates[:top_n], key=lambda c: c[0])
    peaks = []
    for idx, (w, b, vol) in enumerate(top):
        end = (date.fromisoformat(w) + timedelta(days=6)).isoformat()
        top_channel = b["channels"].most_common(1)[0][0] if b["channels"] else None
        peaks.append({
            "label": chr(ord("A") + idx),
            "week_start": w,
            "week_end": end,
            "volume": vol,
            "pct_vs_baseline": round((vol - baseline) / baseline * 100),
            "top_channel": top_channel,
        })
    return peaks


def detect_peaks(rows: list[dict], k: float = 2.0, top_n: int = 3) -> list[dict]:
    weeks: dict[str, dict] = {}
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        w = week_start(pub)
        bucket = weeks.setdefault(w, {"volume": 0, "channels": Counter()})
        bucket["volume"] += 1
        ch = r.get("channel")
        if ch:
            bucket["channels"][ch] += 1
    return _peaks_from_weeks(weeks, k, top_n)


def sentiment_over_time(rows: list[dict]) -> list[dict]:
    acc: dict[str, dict] = defaultdict(lambda: {"positive": 0, "negative": 0, "neutral": 0})
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        bucket = _bucket_sentiment(r.get("sentiment"))
        if bucket == "unknown":
            continue
        acc[week_start(pub)][bucket] += 1
    return [{"week_start": w, **counts} for w, counts in sorted(acc.items())]


def enriched_top_authors(rows: list[dict], top_n: int = 10) -> list[dict]:
    acc: dict[str, dict] = {}
    for r in rows:
        handle = r.get("author_handle")
        if handle is None or is_placeholder_handle(handle):
            continue
        a = acc.setdefault(handle, {
            "mentions": 0, "pos": 0, "neg": 0, "neu": 0,
            "reach_sum": 0.0, "int_sum": 0.0, "channels": Counter(),
        })
        a["mentions"] += 1
        bucket = _bucket_sentiment(r.get("sentiment"))
        if bucket == "positive":
            a["pos"] += 1
        elif bucket == "negative":
            a["neg"] += 1
        elif bucket == "neutral":
            a["neu"] += 1
        a["reach_sum"] += _num(r.get("reach"))
        a["int_sum"] += interactions(r)
        ch = r.get("channel")
        if ch:
            a["channels"][ch] += 1
    out = []
    for handle, a in acc.items():
        m = a["mentions"]
        out.append({
            "author_handle": handle,
            "channel": a["channels"].most_common(1)[0][0] if a["channels"] else None,
            "mentions": m, "pos": a["pos"], "neg": a["neg"], "neu": a["neu"],
            "reach_avg": round(a["reach_sum"] / m) if m else 0,
            "interactions_avg": round(a["int_sum"] / m, 2) if m else 0.0,
        })
    out.sort(key=lambda x: (-x["neg"], -x["mentions"]))
    return out[:top_n]


STOPWORDS = {
    # IT
    "di", "a", "da", "in", "con", "su", "per", "tra", "fra", "il", "lo", "la", "i", "gli",
    "le", "un", "uno", "una", "e", "ed", "o", "ma", "se", "che", "chi", "cui", "non", "come",
    "dove", "quando", "perche", "perché", "anche", "ancora", "questo", "questa", "questi",
    "queste", "quello", "quella", "sono", "sei", "siamo", "siete", "essere", "stato", "stata",
    "ho", "hai", "ha", "abbiamo", "avete", "hanno", "mi", "ti", "ci", "vi", "si", "ne", "del",
    "dello", "della", "dei", "degli", "delle", "al", "allo", "alla", "ai", "agli", "alle",
    "nel", "nella", "nei", "negli", "nelle", "dal", "dalla", "col", "più", "piu", "molto",
    "tutto", "tutti", "tutte", "fa", "già", "gia", "solo", "io", "tu", "lui", "lei", "noi", "voi", "loro",
    # EN
    "the", "and", "or", "but", "if", "of", "to", "in", "on", "at", "for", "with", "as", "is",
    "are", "was", "were", "be", "been", "this", "that", "these", "those", "it", "its", "he",
    "she", "they", "we", "you", "your", "my", "our", "their", "a", "an", "not", "no", "so",
    "very", "all", "can", "will", "just", "from", "by", "about", "out", "up", "do", "does",
    "did", "has", "have", "had", "i", "me", "him", "her", "them", "what", "which", "who",
}
_WORD_RE = re.compile(r"[^\W\d_]{3,}", re.UNICODE)
_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F0FF\U0001F1E6-\U0001F1FF]"
)
_URL_RE = re.compile(r"https?://\S+")
_MENTION_RE = re.compile(r"@\w+")
_HASHTAG_RE = re.compile(r"#\w+", re.UNICODE)


def word_cloud(rows: list[dict], top_n: int = 80) -> list[dict]:
    counts: Counter = Counter()
    sent_sum: dict[str, float] = defaultdict(float)
    sent_cnt: dict[str, int] = defaultdict(int)
    for r in rows:
        text = r.get("text")
        if not text:
            continue
        cleaned = _MENTION_RE.sub(" ", _URL_RE.sub(" ", text)).replace("#", " ")
        words = [w for w in _WORD_RE.findall(cleaned.lower()) if w not in STOPWORDS]
        emojis = _EMOJI_RE.findall(text)
        tokens = words + emojis
        if not tokens:
            continue
        for t in tokens:
            counts[t] += 1
        sentiment = r.get("sentiment")
        if sentiment is not None:
            for t in set(tokens):
                sent_sum[t] += float(sentiment)
                sent_cnt[t] += 1
    out = []
    for term, count in counts.most_common(top_n):
        if sent_cnt[term]:
            sentiment = _bucket_sentiment(sent_sum[term] / sent_cnt[term])
        else:
            sentiment = "unknown"
        out.append({"term": term, "count": count, "sentiment": sentiment})
    return out


def entity_breakdown(rows: list[dict], top_n: int = 25, min_volume: int = 2) -> dict:
    """Hashtag e @menzioni ricorrenti dal testo, con volume (post distinti) e sentiment.
    Normalizzazione lowercase; NULL sentiment escluso dai bucket."""
    def collect(pattern):
        vol: Counter = Counter()
        sent: dict[str, dict] = defaultdict(lambda: {"pos": 0, "neu": 0, "neg": 0})
        for r in rows:
            text = r.get("text") or ""
            found = {m.lower() for m in pattern.findall(text)}
            if not found:
                continue
            s = r.get("sentiment")
            bucket = None
            if s is not None:
                bucket = "pos" if s > 0.33 else "neg" if s < -0.33 else "neu"
            for e in found:
                vol[e] += 1
                if bucket:
                    sent[e][bucket] += 1
        ranked = [(e, v) for e, v in vol.most_common() if v >= min_volume][:top_n]
        return [{"entity": e, "volume": v, "sentiment": sent[e]} for e, v in ranked]
    return {"hashtags": collect(_HASHTAG_RE), "mentions": collect(_MENTION_RE)}


_POST_TYPE_ORDER = ["post", "reply", "repost", "news", "unknown"]


def post_type_breakdown(rows: list[dict]) -> list[dict]:
    acc: dict[str, dict] = {}
    for r in rows:
        pt = r.get("post_type") or "unknown"
        b = acc.setdefault(pt, {"volume": 0, "pos": 0, "neu": 0, "neg": 0, "interactions": 0.0})
        b["volume"] += 1
        b["interactions"] += interactions(r)
        bucket = _bucket_sentiment(r.get("sentiment"))
        if bucket == "positive":
            b["pos"] += 1
        elif bucket == "negative":
            b["neg"] += 1
        elif bucket == "neutral":
            b["neu"] += 1
    total = len(rows)
    out = []
    for pt in _POST_TYPE_ORDER:
        if pt not in acc:
            continue
        b = acc[pt]
        out.append({
            "post_type": pt,
            "volume": b["volume"],
            "share": round(b["volume"] / total, 4) if total else 0.0,
            "sentiment": {"pos": b["pos"], "neu": b["neu"], "neg": b["neg"]},
            "interactions_total": round(b["interactions"]),
            "interactions_avg": round(b["interactions"] / b["volume"], 2) if b["volume"] else 0.0,
        })
    return out


def top_influencers(rows, top_n: int = 10, w_aud: float = 0.6, w_res: float = 0.4):
    by: dict[str, dict] = {}
    for r in rows:
        h = r.get("author_handle") or "(sconosciuto)"
        if is_placeholder_handle(h):
            continue
        a = by.setdefault(h, {"followers": 0.0, "interactions": 0.0, "posts": 0, "pos": 0, "neg": 0, "neu": 0})
        f = r.get("author_followers")
        if f is not None:
            a["followers"] = max(a["followers"], max(0.0, float(f)))
        a["interactions"] += interactions(r)
        a["posts"] += 1
        b = _bucket_sentiment(r.get("sentiment"))
        if b == "positive":
            a["pos"] += 1
        elif b == "negative":
            a["neg"] += 1
        elif b == "neutral":
            a["neu"] += 1
    handles = list(by.keys())
    if not handles:
        return []
    norm_f = normalize_series([by[h]["followers"] for h in handles])
    norm_i = normalize_series([by[h]["interactions"] for h in handles])
    out = []
    for i, h in enumerate(handles):
        a = by[h]
        impact = round(100.0 * (w_aud * norm_f[i] + w_res * norm_i[i]), 1)
        er = round(a["interactions"] / a["followers"], 4) if a["followers"] > 0 else None
        out.append({"author_handle": h, "impact": impact, "followers": round(a["followers"]),
                    "posts": a["posts"], "interactions": round(a["interactions"]),
                    "engagement_rate": er, "pos": a["pos"], "neg": a["neg"], "neu": a["neu"]})
    out.sort(key=lambda x: (-x["impact"], -x["interactions"], x["author_handle"]))
    return out[:top_n]


def domain_breakdown(rows, top_n: int = 10):
    counts: dict[str, dict[str, int]] = {}
    for r in rows:
        d = (r.get("domain") or "").strip()
        if not d:
            continue
        c = counts.setdefault(d, {"total": 0, "cms": 0})
        c["total"] += 1
        if is_cms_default_handle(r.get("author_handle")):
            c["cms"] += 1
    return rank_domains(counts, top_n)


_MEDIA_LABELS = {"PHOTO": "Foto", "VIDEO": "Video", "CAROUSEL": "Carosello", "LINK": "Link", "GIF": "GIF"}


def normalize_media_type(raw: str | None) -> str:
    if not raw or not raw.strip():
        return "(sconosciuto)"
    tokens = [t.strip().upper() for t in raw.split(",") if t.strip()]
    if not tokens:
        return "(sconosciuto)"
    distinct = set(tokens)
    if len(distinct) > 1:
        return "Misto"
    tok = next(iter(distinct))
    return _MEDIA_LABELS.get(tok, tok.title())


def media_type_breakdown(rows):
    c: dict[str, int] = {}
    for r in rows:
        cat = normalize_media_type(r.get("media_type"))
        c[cat] = c.get(cat, 0) + 1
    out = [{"media_type": mt, "volume": v} for mt, v in c.items()]
    out.sort(key=lambda x: (-x["volume"], x["media_type"]))
    return out


def normalize_country(raw: str | None) -> str:
    s = (raw or "").strip()
    if not s or s.lower() == "unknown":
        return "(sconosciuto)"
    return s


_GENDER_MAP = {"M": "M", "MALE": "M", "F": "F", "FEMALE": "F", "OTHER": "Altro"}


def normalize_gender(raw: str | None) -> str:
    s = (raw or "").strip().upper()
    if not s:
        return "(sconosciuto)"
    return _GENDER_MAP.get(s, "Altro")


def country_breakdown(rows, top_n: int = 10):
    c: dict[str, int] = {}
    total = len(rows)
    known = 0
    for r in rows:
        cat = normalize_country(r.get("country"))
        if cat == "(sconosciuto)":
            continue
        known += 1
        c[cat] = c.get(cat, 0) + 1
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))[:top_n]
    return {"items": items, "known": known, "total": total}


def gender_breakdown(rows):
    c: dict[str, int] = {}
    total = len(rows)
    known = 0
    eligible = 0  # righe che POSSONO avere un genere: canale social (persone) o già dichiarato.
    for r in rows:
        cat = normalize_gender(r.get("gender"))
        if (r.get("channel") or "").lower() in SOCIAL_CHANNELS or cat != "(sconosciuto)":
            eligible += 1
        if cat == "(sconosciuto)":
            continue
        known += 1
        c[cat] = c.get(cat, 0) + 1
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))
    return {"items": items, "known": known, "total": total, "eligible": eligible}


def age_breakdown(rows):
    c: dict[str, int] = {}
    total = len(rows)
    known = 0
    eligible = 0  # righe che POSSONO avere un'età: canale social (persone) o già stimate.
    conf_sum = 0.0
    llm_count = 0
    for r in rows:
        band = r.get("estimated_age_band")
        if (r.get("channel") or "").lower() in SOCIAL_CHANNELS or band is not None:
            eligible += 1
        if r.get("age_source") == "llm":
            llm_count += 1
        if band is None:
            continue
        known += 1
        c[band] = c.get(band, 0) + 1
        conf_sum += float(r.get("age_confidence") or 0.0)
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))
    return {"items": items, "known": known, "total": total, "eligible": eligible,
            "avg_confidence": round(conf_sum / known, 3) if known else None,
            "llm_count": llm_count}


def previous_window(start_iso: str, end_iso: str) -> tuple[str, str]:
    s = date.fromisoformat(start_iso[:10])
    e = date.fromisoformat(end_iso[:10])
    duration = (e - s).days + 1
    prev_end = s - timedelta(days=1)
    prev_start = prev_end - timedelta(days=duration - 1)
    return prev_start.isoformat(), prev_end.isoformat()


def momentum_kpis(rows: list[dict], prev_rows: list[dict] | None) -> list[dict]:
    """KPI window-over-window. mentions/interactions (kind 'count') → delta variazione %;
    positive_pct/negative_pct (kind 'share') → delta in punti percentuali. delta None se prev
    assente o (per i count) prev==0."""
    def block(rs):
        n = len(rs)
        inter = round(sum(interactions(r) for r in rs))
        pos = sum(1 for r in rs if r.get("sentiment") is not None and r["sentiment"] > 0.33)
        neg = sum(1 for r in rs if r.get("sentiment") is not None and r["sentiment"] < -0.33)
        return {"mentions": n, "interactions": inter,
                "positive_pct": round(pos / n * 100, 1) if n else 0.0,
                "negative_pct": round(neg / n * 100, 1) if n else 0.0}
    cur = block(rows)
    # Finestra precedente ASSENTE o VUOTA → nessun periodo confrontabile → delta None per TUTTI i KPI
    # (una prev vuota darebbe altrimenti quote come "+53,4 pp" fuorvianti, confrontando con 0%).
    prev = block(prev_rows) if prev_rows else None

    def ratio_delta(c, p):
        if p is None or p == 0:
            return None
        return round((c - p) / p * 100, 1)

    def point_delta(c, p):
        if p is None:
            return None
        return round(c - p, 1)

    def entry(key, label, kind, fn):
        p = prev[key] if prev is not None else None
        return {"key": key, "label": label, "kind": kind,
                "current": cur[key], "previous": p, "delta": fn(cur[key], p)}

    return [
        entry("mentions", "Mentions", "count", ratio_delta),
        entry("interactions", "Interazioni", "count", ratio_delta),
        entry("positive_pct", "% Positivi", "share", point_delta),
        entry("negative_pct", "% Negativi", "share", point_delta),
    ]
