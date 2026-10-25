"""Pure validation/normalisation of hand-written themes (no DB, no LLM).

The output has the SAME shape as the AI taxonomy ``[{id,name,description,keywords}]`` so every
consumer and ``assign_themes`` keep working unchanged. Hard problems are raised as
``ManualThemesError``; soft ones (brand, generic, short, shared words) are returned by
``manual_warnings`` and never silently dropped.

Apostrophes: ``assign_themes`` matches the raw text (no normalisation) and must not change for AI
themes, so a keyword with an apostrophe (' ’ ‘ ʼ) is saved in BOTH forms, straight ' and typographic ’
(deduplicated, counted against the per-theme cap); the straight form gets an ``apostrophe`` warning
that says so («salvo entrambe le forme»). Texts written with ‘ or ʼ are still not found.

Helpers (Task 3, still no LLM): ``suggest_keywords`` and ``coverage_preview`` are pure; the only
DB function is ``text_sample``, a BOUNDED sample of the project's texts (see its docstring) shared by
suggestions, preview and the warnings of the manual save."""
from __future__ import annotations

import re
import sys
import unicodedata
from collections import Counter

from app.ai.themes import (
    _GENERIC_MAX_SHARE, _MIN_SAMPLE_FOR_SHARE, _is_brand_keyword, _slug, _strided, brand_terms,
)
from app.metrics.insights import STOPWORDS

MAX_THEMES = 20
MAX_KEYWORDS = 30
KW_MIN = 3
KW_MAX = 60
NAME_MAX = 60
_SHORT_WARN_LEN = 3  # the AI path demands >= 4 chars; 3 letters are allowed with a warning
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f  ]")
_SPACES = re.compile(r"\s+")
_RAW_KEYWORDS_MAX = 10 * MAX_KEYWORDS   # bounded 422 body: longer lists are rejected up front
_NBSP_LIKE = "\u00a0\u2007\u202f\ufeff"
_TYPO_APOSTROPHES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u02bc": "'"})
_TYPO_FORM = "\u2019"  # forma tipografica salvata accanto a quella dritta


def _invisible(s: str) -> bool:
    """Zero-width/format chars (category Cf, BOM) and non-breaking spaces: they never match."""
    return any(c in _NBSP_LIKE or unicodedata.category(c) == "Cf" for c in s)


class ManualThemesError(ValueError):
    def __init__(self, errors: list[dict]):
        self.errors = errors
        super().__init__(errors[0]["text"] if errors else "Temi non validi")


def _err(theme: int, keyword: str | None, code: str, text: str) -> dict:
    return {"theme": theme, "keyword": keyword, "code": code, "text": text}


def _clean(s: object) -> str:
    return _SPACES.sub(" ", unicodedata.normalize("NFC", str(s or ""))).strip()


def normalize_manual_taxonomy(items: list[dict], previous: list[dict] | None) -> list[dict]:
    if not isinstance(items, list) or not items:
        raise ManualThemesError([_err(0, None, "no_themes", "Serve almeno un tema.")])
    if len(items) > MAX_THEMES:
        raise ManualThemesError([_err(
            0, None, "too_many_themes", f"Massimo {MAX_THEMES} temi (ne hai inviati {len(items)}).")])

    errors: list[dict] = []
    prev_by_id = {t.get("id"): t for t in (previous or []) if isinstance(t, dict)}
    seen_names: set[str] = set()
    cleaned: list[dict] = []
    for i, it in enumerate(items):
        it = it if isinstance(it, dict) else {}
        raw_name = it.get("name")
        name_problem = None
        if raw_name is not None and not isinstance(raw_name, str):
            name_problem = "Il nome del tema deve essere un testo."
        elif isinstance(raw_name, str) and (_CONTROL.search(raw_name.strip()) or _invisible(raw_name.strip())):
            name_problem = "Il nome contiene caratteri non validi o invisibili."
        name = "" if name_problem else _clean(raw_name)
        if name_problem:
            errors.append(_err(i, None, "name_invalid", name_problem))
        elif not name:
            errors.append(_err(i, None, "name_empty", "Il tema ha bisogno di un nome."))
        elif len(name) > NAME_MAX:
            errors.append(_err(i, None, "name_too_long", f"Il nome supera {NAME_MAX} caratteri."))
        elif name.casefold() in seen_names:
            errors.append(_err(i, None, "name_duplicate", f"Esiste già un tema chiamato «{name}»."))
        if name:
            seen_names.add(name.casefold())

        raw = it.get("keywords")
        raw = raw if isinstance(raw, list) else []
        if len(raw) > _RAW_KEYWORDS_MAX:
            errors.append(_err(i, None, "too_many_keywords",
                               f"Massimo {MAX_KEYWORDS} parole chiave per tema."))
            cleaned.append({"name": name, "keywords": [], "id": None})
            continue
        kws: list[str] = []
        seen_kw: set[str] = set()
        for r in raw:
            if isinstance(r, (int, float)) and not isinstance(r, bool):
                r = str(r)
            elif not isinstance(r, str):
                errors.append(_err(i, None, "keyword_invalid", "Ogni parola chiave deve essere un testo."))
                continue
            if _invisible(r):
                errors.append(_err(i, _clean(r)[:KW_MAX], "keyword_invalid",
                                   "La parola contiene caratteri invisibili (spazi speciali o di formato): "
                                   "riscrivila a mano."))
                continue
            k = _clean(r.translate(_TYPO_APOSTROPHES))
            if not k:
                continue
            if len(k) > KW_MAX:
                errors.append(_err(i, k[:KW_MAX] + "…", "keyword_too_long",
                                   f"La parola supera {KW_MAX} caratteri."))
                continue
            if _CONTROL.search(str(r).strip()):
                errors.append(_err(i, k, "keyword_invalid", "La parola contiene caratteri non validi."))
                continue
            if len(k) < KW_MIN:
                errors.append(_err(i, k, "keyword_too_short", f"«{k}» è troppo corta (minimo {KW_MIN} caratteri)."))
                continue
            if k.lower() in STOPWORDS:
                errors.append(_err(i, k, "keyword_stopword", f"«{k}» è una parola troppo comune."))
                continue
            # l'oracolo legge il testo grezzo: con un apostrofo si salvano ENTRAMBE le forme
            for form in ((k, k.replace("'", _TYPO_FORM)) if "'" in k else (k,)):
                if form.lower() in seen_kw:
                    continue
                seen_kw.add(form.lower())
                kws.append(form)
        if not raw or (not kws and not any(e["theme"] == i and e["keyword"] for e in errors)):
            errors.append(_err(i, None, "no_keywords", "Il tema ha bisogno di almeno una parola chiave."))
        elif len(kws) > MAX_KEYWORDS:
            errors.append(_err(i, None, "too_many_keywords",
                               f"Massimo {MAX_KEYWORDS} parole chiave per tema."))
        tid_in = it.get("id")
        cleaned.append({"name": name, "keywords": kws, "id": tid_in if isinstance(tid_in, str) else None})
    if errors:
        raise ManualThemesError(errors)

    used: set[str] = set(prev_by_id)
    out: list[dict] = []
    kept_ids: set[str] = set()
    for c in cleaned:  # first pass: reserve ids that survive from the previous taxonomy
        if c["id"] in prev_by_id and c["id"] not in kept_ids:
            kept_ids.add(c["id"])
        else:
            c["id"] = None
    for c in cleaned:
        if c["id"]:
            tid, desc = c["id"], prev_by_id[c["id"]].get("description") or ""
        else:
            base = _slug(c["name"])
            tid, n = base, 2
            while tid in used or tid in kept_ids:
                tid, n = f"{base}-{n}", n + 1
            used.add(tid)
            desc = ""
        out.append({"id": tid, "name": c["name"], "description": desc, "keywords": c["keywords"]})
    return out


_RUN_RE = re.compile(r"(\w+)(?: (?=(\w+)))?", re.UNICODE)
_SIMPLE_KW_RE = re.compile(r"\w+(?: \w+)?", re.UNICODE)
_FALLBACK_TEXTS = 500
_FALLBACK_CHARS = 3000


class DocIndex:
    r"""Frequenza documentale delle parole chiave su un campione, in UNA passata sui testi.

    Una parola chiave "compare" in un testo se il vero matcher ``(?<!\w)kw(?!\w)`` (IGNORECASE) la
    troverebbe. Per le parole fatte di una o due sequenze ``\w+`` separate da UN spazio questo
    equivale a cercare la sequenza intera (o la coppia adiacente) tra quelle del testo: si contano
    solo le parole richieste, senza tenere in memoria un vocabolario. Le altre (``c++``, ``#saldi``,
    ``l'acqua``, tre o più parole) usano la regex vera su un sottocampione a passo regolare di
    ``_FALLBACK_TEXTS`` testi troncati a ``_FALLBACK_CHARS`` caratteri (con prefiltro sul minuscolo).
    Limite noto: caratteri il cui minuscolo cambia lunghezza (``İ``) possono differire dalla regex."""

    def __init__(self, texts: list[str]):
        self.texts = [t or "" for t in texts]
        self.n = len(self.texts)

    def shares(self, keywords) -> dict[str, float]:
        """{parola minuscola: quota dei testi in cui compare}."""
        if not self.n:
            return {k.lower(): 0.0 for k in keywords}
        simple = {k.lower() for k in keywords if _SIMPLE_KW_RE.fullmatch(k)}
        other = {k.lower(): k for k in keywords if not _SIMPLE_KW_RE.fullmatch(k)}
        out: dict[str, float] = {}
        if simple:
            counts: Counter = Counter()
            for x in self.texts:
                seen = set()
                for w, nxt in _RUN_RE.findall(x):
                    w = w.lower()
                    if w in simple:
                        seen.add(w)
                    if nxt:
                        b = f"{w} {nxt.lower()}"
                        if b in simple:
                            seen.add(b)
                counts.update(seen)
            out.update({k: counts[k] / self.n for k in simple})
        if other:
            sub = [x[:_FALLBACK_CHARS] for x in _strided(self.texts, _FALLBACK_TEXTS)]
            low = [x.lower() for x in sub]
            for kl, k in other.items():
                pat = re.compile(r"(?<!\w)%s(?!\w)" % re.escape(k), re.IGNORECASE | re.UNICODE)
                hit = sum(1 for x, lx in zip(sub, low) if kl in lx and pat.search(x))
                out[kl] = hit / len(sub)
        return out

    def doc_count(self, keyword: str) -> int:
        return round(self.shares([keyword])[keyword.lower()] * self.n)


def manual_warnings(taxonomy: list[dict], tracked_brands: list[dict] | None,
                    sample_texts: "list[str] | DocIndex") -> list[dict]:
    terms = brand_terms(tracked_brands)
    index = sample_texts if isinstance(sample_texts, DocIndex) else \
        DocIndex(_strided([t or "" for t in sample_texts]))
    check_share = index.n >= _MIN_SAMPLE_FOR_SHARE
    usage: dict[str, set[str]] = {}
    for t in taxonomy:
        for k in t.get("keywords", []):
            usage.setdefault(k.lower(), set()).add(t["id"])
    shares = index.shares(list(usage)) if check_share else {}
    out: list[dict] = []
    for t in taxonomy:
        for k in t.get("keywords", []):
            if _is_brand_keyword(k, terms):
                out.append({"theme_id": t["id"], "keyword": k, "code": "brand"})
            if len(k) <= _SHORT_WARN_LEN:
                out.append({"theme_id": t["id"], "keyword": k, "code": "short"})
            if check_share:
                share = shares[k.lower()]
                if share > _GENERIC_MAX_SHARE:
                    out.append({"theme_id": t["id"], "keyword": k, "code": "generic",
                                "share": round(share, 2)})
            if "'" in k:
                out.append({"theme_id": t["id"], "keyword": k, "code": "apostrophe",
                            "variant": k.replace("'", _TYPO_FORM),
                            "text": f"Salvo entrambe le forme dell'apostrofo: «{k}» e "
                                    f"«{k.replace(chr(39), _TYPO_FORM)}»."})
            if len(usage[k.lower()]) > 1:
                out.append({"theme_id": t["id"], "keyword": k, "code": "shared"})
    return out


# --- Campione limitato, parole suggerite, anteprima (Task 3) ---------------------------------
_SAMPLE_CAP = 3000          # testi letti al massimo (suggerimenti + anteprima + avvisi del PUT)
_SAMPLE_TEXT_CHARS = 8000   # troncamento in SQL: ~3000 x 8000 car. = al più ~24 MB per voce in cache
_SAMPLE_BLOCK = 1000        # id per query IN
_SAMPLE_CACHE_MAX_BYTES = 60_000_000  # sopra (testi con ’ = 2 byte/car., emoji 4) si serve senza cache
_SUGGEST_TEXT_CHARS = 3000  # troncamento SOLO per i suggerimenti (non per l'anteprima)
_SUGGEST_MIN_COUNT = 3
_UNIGRAM_MIN = 4


def text_sample(db, project_id: int) -> tuple[list[dict], bool]:
    """Campione deterministico dei testi del progetto: ``([{id, text}], exact)``.

    1) id delle mention non spam / non duplicate (stessi filtri di default di /themes),
       ordinati per id (solo la colonna id, nessun testo);
    2) se sono più di ``_SAMPLE_CAP`` se ne prende uno ogni n/cap a passo REGOLARE:
       ``ids[(i * n) // cap]`` per i = 0..cap-1 (aritmetica intera → stessa scelta a ogni chiamata);
    3) ``substr(text, 1, _SAMPLE_TEXT_CHARS)`` SOLO per gli id scelti, a blocchi di ``_SAMPLE_BLOCK``.

    ``exact`` è vero solo se il campione è l'intero progetto E nessun testo è stato troncato.
    In cache (``graph_cache.theme_sample``, solo se pesa ≤ ``_SAMPLE_CACHE_MAX_BYTES``) con chiave che si invalida da sola: numero di mention
    del progetto (cambia a ogni import/cancellazione), filtri e limiti. Nota Postgres: ``substr``
    decomprime comunque il valore TOAST, quindi il costo è proporzionale ai testi SCELTI (≤ cap),
    mai all'intero progetto."""
    from sqlalchemy import func, select

    from app.metrics import graph_cache
    from app.metrics.sql_summary import _summary_where
    from app.models import Mention

    cap, chars = _SAMPLE_CAP, _SAMPLE_TEXT_CHARS
    data_ver = db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar() or 0
    key = ("theme-sample", project_id, data_ver, True, True, cap, chars)
    cached = graph_cache.theme_sample.get(key)
    if cached is not None:
        return cached["rows"], cached["exact"]
    conds = _summary_where(project_id, None, None, None, True, True)
    ids = db.execute(select(Mention.id).where(*conds).order_by(Mention.id)).scalars().all()
    n = len(ids)
    chosen = list(ids) if n <= cap else [ids[(i * n) // cap] for i in range(cap)]
    exact = n <= cap
    rows: list[dict] = []
    for start in range(0, len(chosen), _SAMPLE_BLOCK):
        block = chosen[start:start + _SAMPLE_BLOCK]
        stmt = (select(Mention.id, func.substr(Mention.text, 1, chars),
                       func.length(Mention.text) > chars)
                .where(Mention.id.in_(block)).order_by(Mention.id))
        for mid, txt, truncated in db.execute(stmt):
            rows.append({"id": mid, "text": txt or ""})
            if truncated:
                exact = False
    if sum(sys.getsizeof(r["text"]) for r in rows) <= _SAMPLE_CACHE_MAX_BYTES:
        graph_cache.theme_sample.put(key, {"rows": rows, "exact": exact})
    return rows, exact


def _doc_tokens(text: str, frequent: set[str] | None = None) -> tuple[set[str], set[str]]:
    """Parole e bigrammi distinti di un testo: stessa pulizia di ``word_cloud`` (URL, @menzioni,
    ``#`` tolti, minuscolo, ``_WORD_RE`` ≥ 3 lettere, ``STOPWORDS``). Bigrammi = due parole separate
    da UN solo spazio (così il bigramma, usato come parola chiave, trova il testo), costruiti solo se
    ``frequent`` è dato e solo con parole che vi compaiono. Parole attaccate a cifre/underscore
    (``abc123``) scartate: ``assign_themes`` non le troverebbe."""
    from app.metrics.insights import _MENTION_RE, _URL_RE, _WORD_RE

    cleaned = _MENTION_RE.sub(" ", _URL_RE.sub(" ", text[:_SUGGEST_TEXT_CHARS])).replace("#", " ").lower()
    words: set[str] = set()
    bigrams: set[str] = set()
    prev = None  # (parola, fine) dell'ultima parola valida
    for m in _WORD_RE.finditer(cleaned):
        w, s, e = m.group(0), m.start(), m.end()
        glued = (s > 0 and (cleaned[s - 1].isalnum() or cleaned[s - 1] == "_")) or \
                (e < len(cleaned) and (cleaned[e].isalnum() or cleaned[e] == "_"))
        if glued or w in STOPWORDS:
            prev = None
            continue
        words.add(w)
        if frequent is not None and prev is not None and cleaned[prev[1]:s] == " " \
                and w in frequent and prev[0] in frequent:
            bigrams.add(f"{prev[0]} {w}")
        prev = (w, e)
    return words, bigrams


def suggest_keywords(texts: list[str], seed: list[str], exclude: set[str], limit: int = 30,
                     brands: set[str] | None = None) -> list[dict]:
    """Parole chiave suggerite dai testi, deterministiche (nessuna AI).

    Senza ``seed``: termini più frequenti (per documento). Con ``seed``: solo i testi che
    contengono una parola del seed (stesso matcher di ``assign_themes``), ordinati per
    ``count × lift`` con ``lift = quota nel sottoinsieme / quota totale``. Esclusi: brand
    (``brands`` = termini di ``brand_terms``), termini in > 50% dei testi, ``exclude`` (parole già
    usate), seed e bigrammi che contengono una parola del seed, ``count < 3``. A parità: ``term`` crescente."""
    from collections import Counter

    from app.metrics.themes import assign_themes

    texts = [t or "" for t in texts]
    total_n = len(texts)
    if not total_n:
        return []
    seed_l = sorted({s.strip().lower() for s in seed or [] if s and s.strip()})
    in_sub: set[int] = set()
    if seed_l:
        rows = [{"i": i, "text": t} for i, t in enumerate(texts)]
        in_sub = {r["i"] for r in assign_themes(rows, [{"id": "seed", "keywords": seed_l}])[0]["seed"]}
        if not in_sub:
            return []
    # Memoria: nessun insieme per documento resta in vita. 1ª passata: parole; 2ª: solo i bigrammi
    # le cui DUE parole compaiono in >= 3 testi (esatto: un bigramma non è mai più frequente delle
    # sue parole), così il Counter non contiene i milioni di bigrammi unici dei testi lunghi.
    wcount: Counter = Counter()
    sub: Counter = Counter()
    for i, t in enumerate(texts):
        w, _ = _doc_tokens(t)
        wcount.update(w)
        if i in in_sub:
            sub.update(w)
    frequent = {w for w, c in wcount.items() if c >= _SUGGEST_MIN_COUNT}
    total: Counter = Counter({w: c for w, c in wcount.items() if len(w) >= _UNIGRAM_MIN})
    if seed_l:
        sub = Counter({w: c for w, c in sub.items() if len(w) >= _UNIGRAM_MIN})
    del wcount
    for i, t in enumerate(texts):
        _, bg = _doc_tokens(t, frequent)
        total.update(bg)
        if i in in_sub:
            sub.update(bg)
    skip = {e.lower() for e in exclude or set()} | set(seed_l)
    terms_b = set(brands or ())

    def _ok(term: str, count: int) -> bool:
        return (count >= _SUGGEST_MIN_COUNT and term not in skip
                and total[term] / total_n <= _GENERIC_MAX_SHARE
                and not (terms_b and _is_brand_keyword(term, terms_b)))

    if not seed_l:
        cands = [(t, c) for t, c in total.items() if _ok(t, c)]
        cands.sort(key=lambda tc: (-tc[1], tc[0]))
        return [{"term": t, "count": c, "share": round(c / total_n, 4), "lift": None}
                for t, c in cands[:limit]]

    sub_n = len(in_sub)
    scored = []
    seed_words = set(seed_l)
    for t, c in sub.items():
        # un bigramma che contiene una parola del seed non aggiunge mention: il seed le trova già
        if not _ok(t, c) or (" " in t and seed_words & set(t.split())):
            continue
        share = c / sub_n
        lift = share / (total[t] / total_n)
        scored.append((t, c, share, lift, c * lift))
    scored.sort(key=lambda x: (-x[4], x[0]))
    return [{"term": t, "count": c, "share": round(share, 4), "lift": round(lift, 2)}
            for t, c, share, lift, _ in scored[:limit]]


def coverage_preview(taxonomy: list[dict], texts: list) -> dict:
    """Quante mention del campione classificherebbe questa tassonomia (vero ``assign_themes``)."""
    from app.metrics.themes import assign_themes

    rows = [t if isinstance(t, dict) else {"text": t or ""} for t in texts]
    by_theme, classified = assign_themes(rows, taxonomy)
    n = len(rows)

    def pct(x: int) -> float:
        return round(x / n * 100, 1) if n else 0.0

    return {"total": n, "classified": classified, "pct": pct(classified),
            "themes": [{"id": t["id"], "name": t.get("name", t["id"]),
                        "count": len(by_theme.get(t["id"], [])), "pct": pct(len(by_theme.get(t["id"], [])))}
                       for t in taxonomy]}
