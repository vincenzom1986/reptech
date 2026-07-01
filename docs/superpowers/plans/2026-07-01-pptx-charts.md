# Grafici PPTX — pannelli Dashboard nel deck — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aggiungere 7 slide al deck PPTX (`build_deck`) coi pannelli Dashboard recenti, riusando le funzioni pure esistenti + chart nativi python-pptx; geo/demo con gate copertura 15%.

**Architecture:** Solo `app/exports/pptx.py` (import + 2 helper `_stacked`/`_coverage_ok` + nuove slide in `build_deck`) + aggiornamento conteggi/test in `tests/test_pptx.py`. Deck deterministico; nessuna migrazione/dipendenza; endpoint invariato.

**Tech Stack:** python-pptx (già presente), pytest.

## Global Constraints
- Solo funzioni PURE esistenti (`weekly_interactions`, `sentiment_over_time`, `top_influencers`, `domain_breakdown`, `media_type_breakdown`, `country_breakdown`, `gender_breakdown`) → deck deterministico, nessun ricalcolo divergente. NESSUNA nuova dipendenza, NESSUNA migrazione, endpoint invariato.
- 5 slide **incondizionate** (Sentiment-nel-tempo, Interazioni-nel-tempo, Domini, Tipo-media, Top-influencer) + 2 **condizionate** Geo/Demografia con **gate copertura 15%** (`known/total*100 >= 15`; sotto → slide OMESSA). Country e gender valutati separatamente.
- Conteggi slide attesi: completo (rows+taxonomy+insight, fixture senza country/gender → geo/demo omesse) **9→14**; senza-condizionali **7→12**; 0-righe **2** (invariato).
- `_bar`/`_stacked` tollerano liste vuote (fallback `["—"]`) → slide sempre valida.
- Smoke Postgres NON necessario (nessun SQL; `build_deck` opera in memoria su liste di dict).
- Verifica: `cd backend && .venv/bin/python -m pytest`.
- Trailer commit ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/exports/pptx.py` — import + `_stacked`/`_coverage_ok` + `build_deck`.
- `backend/tests/test_pptx.py` — conteggi + nuovi test titoli/gate.

---

### Task 1: nuove slide nel deck + test

**Files:**
- Modify: `backend/app/exports/pptx.py`
- Modify: `backend/tests/test_pptx.py`

**Interfaces:**
- Consumes: funzioni pure `insights.py` (già esistenti). Produces: deck con 7 slide in più.

- [ ] **Step 1: aggiorna/aggiungi i test** — sostituisci l'INTERO `backend/tests/test_pptx.py` con:
```python
import io

from pptx import Presentation

from app.exports.pptx import build_deck
from app.metrics.indices import DEFAULT_INDEX_CONFIG

ROWS = [
    {"author_handle": "@joe", "text": "love it", "channel": "x", "sentiment": 1.0, "reach": 100,
     "likes": 3, "post_type": "post", "published_at": "2026-05-01T00:00:00+00:00"},
    {"author_handle": "@ann", "text": "hate it", "channel": "web", "sentiment": -1.0, "reach": 50,
     "post_type": "reply", "published_at": "2026-05-08T00:00:00+00:00"},
]
PERIOD = {"from": "2026-05-01", "to": "2026-05-31", "channel": None}
TAXONOMY = [{"id": "amore", "name": "Amore", "description": "", "keywords": ["love"]}]
INSIGHT = {"summary": "Sintesi", "themes": [{"title": "T", "detail": "d"}], "anomalies": [],
           "recommendations": [{"title": "R", "detail": "fai X"}], "caveats": []}

# righe con country/gender valorizzati (copertura 100%) → geo/demo presenti
GEO_ROWS = [
    {**ROWS[0], "country": "Italy", "gender": "M"},
    {**ROWS[1], "country": "Italy", "gender": "F"},
]


def _slides(data: bytes) -> int:
    return len(Presentation(io.BytesIO(data)).slides)


def _titles(data: bytes) -> list[str]:
    prs = Presentation(io.BytesIO(data))
    out = []
    for sl in prs.slides:
        for sh in sl.shapes:
            if sh.has_text_frame and sh.text_frame.text:
                out.append(sh.text_frame.text.split("\n")[0])
                break
    return out


def test_build_deck_full_has_14_slides_with_new_panels():
    data = build_deck(ROWS, DEFAULT_INDEX_CONFIG, "Progetto X", PERIOD, insight=INSIGHT, taxonomy=TAXONOMY)
    assert isinstance(data, bytes) and len(data) > 0
    assert _slides(data) == 14  # 9 originali + 5 nuove incondizionate (geo/demo omesse: no country/gender)
    titles = _titles(data)
    for t in ["Sentiment nel tempo", "Interazioni nel tempo", "Domini", "Tipo media", "Top influencer per impatto"]:
        assert t in titles, f"slide mancante: {t}"
    assert "Geo · Paese" not in titles and "Demografia · Genere" not in titles


def test_build_deck_without_conditionals_has_12_slides():
    data = build_deck(ROWS, DEFAULT_INDEX_CONFIG, "Progetto X", PERIOD)
    assert _slides(data) == 12  # niente temi/insight; geo/demo omesse


def test_build_deck_empty_rows_is_minimal():
    data = build_deck([], DEFAULT_INDEX_CONFIG, "Vuoto", PERIOD)
    assert _slides(data) == 2  # title + nota "Nessun dato"


def test_geo_demo_slides_present_when_coverage_ok():
    data = build_deck(GEO_ROWS, DEFAULT_INDEX_CONFIG, "P", PERIOD)
    titles = _titles(data)
    assert "Geo · Paese" in titles and "Demografia · Genere" in titles
    assert _slides(data) == 14  # 12 senza-condizionali + 2 gated geo/demo
```

- [ ] **Step 2: esegui → falliscono**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_pptx.py -q`
Expected: FAIL (il deck attuale ha 9/7 slide, senza le nuove slide/titoli).

- [ ] **Step 3: import + helper** — in `backend/app/exports/pptx.py`:
  1. Sostituisci la riga di import da insights:
```python
from app.metrics.insights import enriched_top_authors, weekly_volume
```
con:
```python
from app.metrics.insights import (
    enriched_top_authors, weekly_volume, weekly_interactions, sentiment_over_time,
    top_influencers, domain_breakdown, media_type_breakdown, country_breakdown, gender_breakdown,
)
```
  2. Dopo la funzione `_bar` (prima di `build_deck`), aggiungi:
```python
def _stacked(slide, categories, series):
    # Barre impilate multi-serie; stesso fallback atomico di _bar.
    if not categories:
        categories = ["—"]
        series = [(name, [0]) for name, _ in series]
    cd = CategoryChartData()
    cd.categories = categories
    for name, vals in series:
        cd.add_series(name, tuple(vals))
    slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, Inches(0.7), Inches(1.5), Inches(12), Inches(5.3), cd)


def _coverage_ok(b, threshold: int = 15) -> bool:
    # gate onestà: mostra il breakdown solo se la copertura (valorizzati/totale) >= soglia.
    return bool(b["total"]) and (b["known"] / b["total"] * 100) >= threshold
```

- [ ] **Step 4: nuove slide in `build_deck`** — sostituisci l'INTERO corpo di `build_deck` (da `def build_deck(...)` fino al `return out.getvalue()` finale) con:
```python
def build_deck(rows, config, project_name, period, insight=None, taxonomy=None):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1. Title
    s = _blank(prs)
    _title(s, project_name, top=2.6)
    sub = ["Report di analisi"]
    if period.get("from") or period.get("to"):
        sub.append(f"Periodo: {period.get('from') or '…'} – {period.get('to') or '…'}")
    if period.get("channel"):
        sub.append(f"Canale: {period['channel']}")
    _bullets(s, sub, top=3.6)

    if not rows:
        s = _blank(prs)
        _title(s, "Nessun dato")
        _bullets(s, ["Nessun dato per i filtri selezionati."])
        out = io.BytesIO(); prs.save(out); return out.getvalue()

    summary = summarize(rows)
    sb = summary["sentiment_breakdown"]

    # 2. Panoramica
    s = _blank(prs); _title(s, "Panoramica")
    _bullets(s, [
        f"Mentions: {_it(summary['total_mentions'])}",
        f"Reach totale: {_it(summary['total_reach'])}",
        f"Interazioni: {_it(summary['total_interactions'])}",
        f"Sentiment — Positivo: {sb['positive']} · Neutro: {sb['neutral']} · Negativo: {sb['negative']}",
    ])

    # 3. Sentiment (torta)
    s = _blank(prs); _title(s, "Sentiment")
    cd = CategoryChartData()
    cd.categories = ["Positivo", "Neutro", "Negativo"]
    cd.add_series("Sentiment", (sb["positive"], sb["neutral"], sb["negative"]))
    s.shapes.add_chart(XL_CHART_TYPE.PIE, Inches(2.5), Inches(1.5), Inches(8), Inches(5), cd)

    # 3b. Sentiment nel tempo (barre impilate)
    st = sentiment_over_time(rows)
    s = _blank(prs); _title(s, "Sentiment nel tempo")
    _stacked(s, [x["week_start"] for x in st], [
        ("Positivo", [x["positive"] for x in st]),
        ("Neutro", [x["neutral"] for x in st]),
        ("Negativo", [x["negative"] for x in st]),
    ])

    # 4. Volume nel tempo (barre)
    wv = weekly_volume(rows)
    s = _blank(prs); _title(s, "Volume nel tempo")
    _bar(s, [w["week_start"] for w in wv], [w["volume"] for w in wv], XL_CHART_TYPE.COLUMN_CLUSTERED)

    # 4b. Interazioni nel tempo (barre)
    wi = weekly_interactions(rows)
    s = _blank(prs); _title(s, "Interazioni nel tempo")
    _bar(s, [w["week_start"] for w in wi], [w["interactions"] for w in wi], XL_CHART_TYPE.COLUMN_CLUSTERED)

    # 5. Canali (barre)
    ch = summary["channel_breakdown"][:10]
    s = _blank(prs); _title(s, "Mention per canale")
    _bar(s, [str(c["channel"] or "(n/d)") for c in ch], [c["volume"] for c in ch], XL_CHART_TYPE.BAR_CLUSTERED)

    # 5b. Domini (barre)
    dom = domain_breakdown(rows)
    s = _blank(prs); _title(s, "Domini")
    _bar(s, [d["domain"] for d in dom], [d["volume"] for d in dom], XL_CHART_TYPE.BAR_CLUSTERED)

    # 5c. Tipo media (barre)
    mt = media_type_breakdown(rows)
    s = _blank(prs); _title(s, "Tipo media")
    _bar(s, [m["media_type"] for m in mt], [m["volume"] for m in mt], XL_CHART_TYPE.BAR_CLUSTERED)

    # 5d. Geo · Paese (condizionale: copertura >= 15%)
    cb = country_breakdown(rows)
    if _coverage_ok(cb):
        s = _blank(prs); _title(s, "Geo · Paese")
        _bar(s, [i["label"] for i in cb["items"]], [i["volume"] for i in cb["items"]], XL_CHART_TYPE.BAR_CLUSTERED)

    # 5e. Demografia · Genere (condizionale: copertura >= 15%)
    gb = gender_breakdown(rows)
    if _coverage_ok(gb):
        s = _blank(prs); _title(s, "Demografia · Genere")
        _bar(s, [i["label"] for i in gb["items"]], [i["volume"] for i in gb["items"]], XL_CHART_TYPE.BAR_CLUSTERED)

    # 6. Indici
    vis = visibility_index(daily_visibility_components(rows), config["visibility_weights"])
    rep = reputational_impact_index(rows, config)
    s = _blank(prs); _title(s, "Indici")
    _bullets(s, [
        f"Indice di Visibilità: {vis['value']:.1f} / 100",
        f"Impatto Reputazionale: {rep['value']:.1f}",
        f"Copertura sentiment: {rep['coverage'] * 100:.0f}%",
    ])

    # 7. Temi (condizionale)
    if taxonomy:
        themes = theme_breakdown(rows, None, taxonomy, config)["themes"][:8]
        s = _blank(prs); _title(s, "Temi principali")
        _table(s, ["Tema", "Volume", "Share", "Sentiment"], [
            [t["name"], str(t["volume"]), f"{t['share'] * 100:.0f}%",
             f"{t['sentiment_score']:.2f}" if t["sentiment_score"] is not None else "—"]
            for t in themes
        ])

    # 8. Top autori
    authors = enriched_top_authors(rows)[:10]
    s = _blank(prs); _title(s, "Top autori")
    _table(s, ["Autore", "Mentions", "Pos/Neg", "Interaz. medie"], [
        [str(a["author_handle"]), str(a["mentions"]), f"{a['pos']}/{a['neg']}", str(a["interactions_avg"])]
        for a in authors
    ])

    # 8b. Top influencer per impatto (tabella)
    infl = top_influencers(rows)[:10]
    s = _blank(prs); _title(s, "Top influencer per impatto")
    _table(s, ["Autore", "Impatto", "Follower", "Interazioni"], [
        [str(a["author_handle"]), f"{a['impact']:.1f}", _it(a["followers"]), _it(a["interactions"])]
        for a in infl
    ])

    # 9. Insight AI (condizionale)
    if insight:
        s = _blank(prs); _title(s, "Insight AI")
        lines = []
        if insight.get("summary"):
            lines.append(insight["summary"])
        for t in insight.get("themes", [])[:4]:
            lines.append(f"• {t.get('title', '')}: {t.get('detail', '')}")
        for r in insight.get("recommendations", [])[:4]:
            lines.append(f"→ {r.get('title', '')}: {r.get('detail', '')}")
        _bullets(s, lines or ["(nessun contenuto)"], size=14)

    out = io.BytesIO(); prs.save(out); return out.getvalue()
```

- [ ] **Step 5: esegui i test → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_pptx.py -q`
Expected: PASS (4 test: 14 con nuovi titoli, 12 senza-condizionali, 2 vuoto, gate geo/demo).

- [ ] **Step 6: suite backend intera → verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS. `tests/test_export_api.py` (`len(prs.slides) >= 7`) resta valido (12/14 ≥ 7).

- [ ] **Step 7: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/exports/pptx.py backend/tests/test_pptx.py
git commit -m "$(printf 'feat(pptx): 7 slide nuove nel deck (interazioni/sentiment-tempo/influencer/domini/media/geo/demo)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** 5 slide incondizionate + 2 gated → Step 4; helper `_stacked`/`_coverage_ok` → Step 3; conteggi 14/12/2 + gate test → Step 1. Ordine slide come da spec.

**Placeholder scan:** codice completo (intero `build_deck` + helper + test). Nessun TBD.

**Type consistency:** funzioni pure riusate con le firme reali (`weekly_interactions`→interactions, `sentiment_over_time`→positive/negative/neutral, `top_influencers`→impact/followers/interactions, `domain_breakdown`→domain/volume, `media_type_breakdown`→media_type/volume, `country`/`gender_breakdown`→{items:[{label,volume}],known,total}); `_coverage_ok` legge `known`/`total`; `_stacked` firma `(slide, categories, series=list[(name, seq)])`.

**Rischi:** (a) conteggi: fixture ROWS senza country/gender → geo/demo omesse → completo 14/senza-cond 12; GEO_ROWS (country/gender 100%) → geo+demo presenti → 14. (b) `_bar`/`_stacked` fallback su liste vuote → nessuna slide malformata (domini/media vuoti sul fixture ROWS → "—"). (c) determinismo: solo funzioni pure, nessun LLM/SQL → deck riproducibile; smoke Postgres non serve. (d) `top_influencers`/`enriched_top_authors` su ROWS (@joe/@ann non-placeholder) → table popolata. (e) endpoint/consumer invariati (build_deck stessa firma).
