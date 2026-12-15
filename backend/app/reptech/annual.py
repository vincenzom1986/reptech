"""Vista annuale (RF-WEB-DASH-VIS-OBB-001…004): social e conflittualità a confronto, per anno.

Per ogni ente: post e interlocuzioni dell'anno (dai contenuti arricchiti) accanto ai dati forniti
dalla Banca (rapporti, reclami, esposti, ricorsi ABF, finanziamenti, raccolta), anche scalati ogni
100.000 rapporti. Mediane tra enti, ottile di posizionamento sulle interlocuzioni per 100.000
rapporti, correlazione di rango tra interlocuzioni e reclami/esposti/ricorsi. Anno scelto + i due
precedenti (confronto richiesto da VIS-OBB-004). Funzioni pure: la raccolta dati è in `annual`.

Ottile a rango centrato (decisione I21), vedi `octiles`. Perimetro per anno (decisione I22): per l'anno
`y` gli enti sono quelli della versione del Dizionario Enti in vigore al 31/12 di `y` (se nessuna è in
vigore, la più vecchia): post, interlocuzioni, totali, mediane, ottili e correlazioni dell'anno solo su
quegli enti. Nome e categoria mostrati dall'ultima versione; per un ente che non c'è più, da quella
dell'anno. Il filtro per categoria usa la categoria dell'ente nel perimetro dell'anno.
"""
from __future__ import annotations

import math
from collections import Counter
from datetime import date
from fractions import Fraction

from sqlalchemy.orm import Session

PER = 100_000
BANK_FIELDS = ("rapporti", "reclami", "esposti", "ricorsi_abf", "finanziamenti", "raccolta")
SCALED = ("posts", "interlocutions", "reclami", "esposti", "ricorsi_abf", "finanziamenti", "raccolta")
MEDIAN_FIELDS = ("reclami", "esposti", "ricorsi_abf", "interlocutions", "finanziamenti", "raccolta")
CONFLICT = ("reclami", "esposti", "ricorsi_abf")
N_TILES = 8


def per100k(value, rapporti) -> float | None:
    if value is None or not rapporti:
        return None
    return round(value * PER / rapporti, 2)


def median(values) -> float | None:
    v = sorted(x for x in values if x is not None)
    if not v:
        return None
    m = len(v) // 2
    return round(v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2, 2)


def octiles(values: dict[str, float]) -> dict[str, int]:
    """Ottile (1…8) di ogni ente nella distribuzione dei valori: 1 = valori più bassi, 8 = più alti.
    Rango centrato (decisione I21): ottile = ⌈8·(rango − ½)/n⌉, minimo 1; i pari merito prendono il
    rango medio. Simmetrico: con n enti distinti il più basso e il più alto stanno a distanza uguale
    dagli estremi; tutti pari merito → 4; un solo ente → 4. Calcolo in frazioni esatte (i ranghi medi
    sono multipli di ½): nessun errore di virgola mobile quando 8·(rango − ½)/n è un intero."""
    keys = list(values)
    ranks = _ranks([values[k] for k in keys])
    n = len(keys)
    return {k: max(1, math.ceil(Fraction(N_TILES) * (2 * Fraction(r) - 1) / (2 * n)))
            for k, r in zip(keys, ranks)}


def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1          # ranghi medi sui pari merito
        i = j + 1
    return r


def spearman(xs: list[float], ys: list[float]) -> float | None:
    """Correlazione di rango di Spearman (−1…1); None con meno di 3 enti o varianza nulla."""
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx, vy = sum((a - mx) ** 2 for a in rx), sum((b - my) ** 2 for b in ry)
    if not vx or not vy:
        return None
    return round(cov / math.sqrt(vx * vy), 3)


def year_block(rows, stats: dict[str, dict], meta: dict[str, dict], keys: list[str]) -> dict:
    """Indicatori di un anno. `rows` = righe di `analytics.fetch_rows` dell'anno, una per valutazione.

    Per ente contano tutte le sue valutazioni (D7): post e interlocuzioni, quindi anche ottili, mediane
    e correlazioni. Nei totali dell'anno i post si contano per contenuto, una volta sola, e le
    interlocuzioni per valutazione (D8)."""
    from app.reptech.pairs import distinct_contents
    user = [r for r in rows if r.source_type == "post" and r.author_role == "utente"]
    posts = Counter(r.target_entity for r in user)
    ils = Counter(r.target_entity for r in rows
                  if r.source_type == "post" and r.author_role == "utente" and r.is_interlocution)
    ents = []
    for k in keys:
        s = stats.get(k) or {}
        e = {"entity": k, "name": meta.get(k, {}).get("name", k), "category": meta.get(k, {}).get("category"),
             "posts": posts.get(k, 0), "interlocutions": ils.get(k, 0),
             **{f: s.get(f) for f in BANK_FIELDS}, "has_stats": bool(s)}
        for f in SCALED:
            e[f"{f}_100k"] = per100k(e[f], e["rapporti"])
        ents.append(e)
    scored = {e["entity"]: e["interlocutions_100k"] for e in ents if e["interlocutions_100k"] is not None}
    # anno senza contenuti social (es. storico precedente alla raccolta): il posizionamento sulle
    # interlocuzioni non ha significato → niente ottili, non "tutti a pari merito"
    tiles = octiles(scored) if scored and sum(ils.values()) > 0 else {}
    for e in ents:
        e["octile"] = tiles.get(e["entity"])
    medians = {f: {"raw": median(e[f] for e in ents if e["has_stats"] or f == "interlocutions"),
                   "per_100k": median(e[f"{f}_100k"] for e in ents)} for f in MEDIAN_FIELDS}
    correlations = {}
    for f in CONFLICT:
        pairs = [(e["interlocutions_100k"], e[f"{f}_100k"]) for e in ents
                 if e["interlocutions_100k"] is not None and e[f"{f}_100k"] is not None]
        correlations[f] = {"spearman": spearman([a for a, _ in pairs], [b for _, b in pairs]), "n": len(pairs)}
    return {"entities": sorted(ents, key=lambda x: (-(x["interlocutions_100k"] or -1), x["entity"])),
            "medians": medians, "correlations": correlations,
            "totals": {"posts": len(distinct_contents(user)), "interlocutions": sum(ils.values()),
                       "entities_with_stats": sum(e["has_stats"] for e in ents)}}


# --- raccolta dati --------------------------------------------------------------------------

def available_years(db: Session, project_id: int, data_years: list[str]) -> list[int]:
    from app.models import EntityStats
    stat_years = {y for (y,) in db.query(EntityStats.year).filter(EntityStats.project_id == project_id).distinct()}
    return sorted(stat_years | {int(y) for y in data_years})


def annual(db: Session, project_id: int, f, year: int | None) -> dict:
    """`f` = ReptechFilters (si usano ente/categoria/fonte/lingua; periodo, topic e sentiment no)."""
    from app.models import EntityStats
    from app.reptech import analytics as ra
    meta = ra.entity_meta(db, project_id)
    years_all = available_years(db, project_id, ra.filters_meta(db, project_id, meta)["years"])
    if year is None:
        year = years_all[-1] if years_all else None
    if year is None:
        return {"year": None, "years": [], "available_years": [], "by_year": {}}
    years = [year - 2, year - 1, year]
    perimeters = {}
    for y in years:
        # perimetro dell'anno (I22): versione in vigore al 31/12; filtro per ente per chiave, per
        # categoria sulla categoria dell'ente in quella versione
        up = ra.entity_upload_on(db, project_id, date(y, 12, 31))
        meta_y = ra.entity_meta_on(db, project_id, date(y, 12, 31))
        wanted = ra._entity_filter(f, meta_y)
        keys_y = sorted(k for k in meta_y if wanted is None or k in wanted)
        perimeters[y] = (up, meta_y, keys_y)
    seen = set().union(*(set(p[2]) for p in perimeters.values()))
    by_year = {}
    for y in years:
        up, meta_y, keys_y = perimeters[y]
        rows = []
        if keys_y:                    # nessun ente nel perimetro → nessuna riga (non "nessun filtro")
            fy = ra.ReptechFilters(period=str(y), entities=tuple(keys_y), channels=f.channels, langs=f.langs)
            rows = ra.fetch_rows(db, project_id, fy, meta_y)
        stats = {s.entity_key: {k: getattr(s, k) for k in BANK_FIELDS}
                 for s in db.query(EntityStats).filter(EntityStats.project_id == project_id, EntityStats.year == y)}
        shown = {k: meta.get(k) or meta_y[k] for k in keys_y}       # nome e categoria: ultima versione
        block = year_block(rows, stats, shown, keys_y)
        block["perimeter"] = {"effective_from": up.effective_from.isoformat() if up else None,
                              "entities": len(keys_y), "not_in_perimeter": sorted(seen - set(keys_y))}
        by_year[str(y)] = block
    return {"year": year, "years": years, "available_years": years_all, "by_year": by_year}
