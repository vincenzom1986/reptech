# Onda 4 (mini) — Interazioni (engagement derivato) per tipo

**Data:** 2026-06-24
**Branch previsto:** `onda4-interazioni-per-tipo` (off `main` @ `3b74f52`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Completare il pezzo rimandato dell'Onda 3: mostrare una metrica di **engagement numerico** per tipo di conversazione (post/reply/repost/news), e sistemare i punti che oggi mostrano **0**.

**Scoperta chiave (dal dato reale):** i componenti di interazione sono **già mappati e popolati** (`Favorites→likes`, `Retweets→shares`, `Sender Followers Count→author_followers`; gli alias in `mapping.py` li coprono già). Il problema non è il mapping: è che il campo aggregato `engagement` non viene **mai derivato** dai componenti (Brandwatch Engage e molti tool non hanno una colonna "engagement" singola), quindi `total_engagement`, l'engagement medio dei Top autori e il KPI mostrano 0. `reach` è 0 perché in questo export non esiste proprio.

**Metrica scelta (hybrid, robusta tra tool):** **Interazioni = somma dei componenti presenti (likes + comments + shares)**; se per una riga **nessun componente è presente** (tutti None — il tool non li esporta), **fallback al campo aggregato `engagement`** fornito dal tool. Così funziona sia con export "a componenti" (Brandwatch Engage: Favorites→likes, Retweets→shares) sia con export "solo aggregato" (alcuni Sprinklr/altri che danno solo un "Total Engagement"). Escluse le views (reach-like). Verificato sul dato reale: Brandwatch ha likes (7.354 non-zero) + shares (1.495), comments assenti → qui interazioni ≈ likes+shares.

**In scope:**
- Funzione pura `interactions(row)`.
- Interazioni totali + medie **per tipo** (`post_type_breakdown`) → pannello "Tipo di conversazione".
- Fix dei KPI globali oggi a 0: KPI Dashboard "Engagement"→"Interazioni" (`total_interactions`); Top autori "Eng. medio"→"Interaz. medie" (`interactions_avg`).

**Fuori scope:**
- Export CSV/Excel e AI digest (`summarize.total_engagement` e il campo `engagement` restano INVARIATI — niente impatto su output/insight).
- `reach` (nessun dato sorgente; resta 0).
- Modifiche al mapping/ingest (i componenti sono già mappati; nessuna migrazione, nessuna nuova colonna).

## 2. Backend — funzione unica + applicazione

**Funzione pura** in `app/metrics/aggregate.py` (accanto a `_num`/`_bucket_sentiment`):
```python
def interactions(row: dict) -> float:
    # hybrid: somma dei componenti se almeno uno è presente (anche se 0),
    # altrimenti fallback al campo aggregato `engagement` fornito dal tool.
    if any(row.get(k) is not None for k in ("likes", "comments", "shares")):
        return _num(row.get("likes")) + _num(row.get("comments")) + _num(row.get("shares"))
    return _num(row.get("engagement"))
```
"Componente presente" = valore non-None (anche `0` conta: la colonna esiste, è solo zero → non si fa fallback). DRY: tutti i punti sotto la riusano. Nessuna nuova colonna DB; `likes/comments/shares/engagement` sono già colonne canoniche servite da `_fetch_rows` (niente `raw` a query-time — perf D2 ok).

1. **`post_type_breakdown`** (`app/metrics/insights.py`): ogni elemento guadagna `interactions_total` (somma) e `interactions_avg` (`round(total/volume, 2)`, 0.0 se volume 0). Ordine/campi esistenti invariati (additivo).
2. **`summarize`** (`app/metrics/aggregate.py`): nuova chiave `total_interactions = sum(interactions(r) for r in rows)`. **`total_engagement` resta invariato** (export/digest non cambiano).
3. **`enriched_top_authors`** (`app/metrics/insights.py`): il campo `engagement_avg` (oggi 0, dal campo `engagement`) è **sostituito** da `interactions_avg = round(sum(interactions) / mentions, 2)`. `reach_avg` invariato. (Consumato solo dalla TopAuthorsTable.)

`analytics_summary` non cambia struttura: i nuovi campi fluiscono attraverso `summarize` e `post_type_breakdown` già wired.

**Modello dati esteso:**
```json
// post_type_breakdown[i]: { ...esistente..., "interactions_total": 8421, "interactions_avg": 0.59 }
// summary:                 { ..., "total_interactions": 41250 }
// top_authors_enriched[i]: { ..., "interactions_avg": 1.7 }   // era engagement_avg
```

## 3. Frontend / UX

- **`api.ts`:** `ConversationType` += `interactions_total: number; interactions_avg: number`; `AnalyticsSummary` += `total_interactions: number`; `EnrichedAuthorRow.engagement_avg` rinominato in `interactions_avg`.
- **KPI Dashboard:** la card "Engagement" (oggi `summary.total_engagement`) diventa **"Interazioni"** con `summary.total_interactions`.
- **Pannello "Tipo di conversazione" (`ConversationTypes`):** sotto ogni tipo, accanto al mini-split sentiment, una caption: **"⌀ {interactions_avg} interazioni · {interactions_total} tot"** (media comparabile tra tipi di volume diverso).
- **Top autori (`TopAuthorsTable`):** colonna "Eng. medio" → **"Interaz. medie"** con `interactions_avg`.
- Nessuna nuova dipendenza; riuso stile/token esistenti.

## 4. Testing

- **Backend pytest** (funzioni pure): `interactions(row)` — componenti presenti → somma (likes+comments+shares, None→0 via `_num`); **almeno un componente presente anche se 0 → NON fa fallback** (resta la somma, es. 0); **tutti i componenti None → fallback a `engagement`**; riga vuota → 0; valori non-interi coerced via `_num`. Poi `post_type_breakdown` (interactions_total/avg per tipo, avg=round2, avg=0 se volume 0); `summarize` (total_interactions corretto, total_engagement invariato); `enriched_top_authors` (interactions_avg sostituisce engagement_avg). Endpoint `GET /analytics/summary` espone `total_interactions` e `conversation_types[].interactions_total/avg`.
- **Frontend vitest/build:** nessun nuovo helper puro; KPI/pannello/tabella verificati via `npm run build` (TS strict) + suite esistente verde.
- **e2e Playwright** (manuale, da convenzione): su 57k reali → KPI "Interazioni" non-zero, interazioni per tipo nel pannello, "Interaz. medie" nei Top autori. (Atteso: likes 7354 + shares 1495 → interazioni > 0.)

## 5. Note di metodo / rischi

- **Sostituzione `engagement_avg`→`interactions_avg` nei Top autori:** cambia un campo esistente, ma è consumato solo dalla `TopAuthorsTable` (aggiornata nella stessa onda) → nessun consumer rotto.
- **`total_engagement` lasciato vivo:** evita di toccare export/AI digest; coesistono `total_engagement` (campo grezzo, ~0 qui) e `total_interactions` (derivato). Il KPI usa il secondo.
- **Comments assenti** in questo export (Brandwatch Engage non ha una colonna commenti mappata) → `interactions ≈ likes + shares`. La funzione somma ciò che c'è (None→0). Se un futuro tool fornisce i commenti, entrano automaticamente.
- **Fallback hybrid (rate-vs-count):** il fallback al campo `engagement` scatta SOLO quando likes/comments/shares sono tutti None (export "solo aggregato"). Alcuni tool esprimono `engagement` come *rate* (0–1) anziché conteggio: in quel caso il valore di fallback è un rate, non un conteggio — caveat noto e accettato (riguarda solo gli export senza componenti). Per gli export a componenti (Brandwatch) il fallback non scatta mai.
- **Coerenza con Onda 3:** stessa filosofia (funzione pura, analytics on-the-fly su colonne canoniche, niente `raw`, niente migrazioni).

## 6. Riuso esistente (riepilogo)

- `_num` (`app/metrics/aggregate.py`) → coercion dei componenti in `interactions`.
- `post_type_breakdown` (Onda 3, `insights.py`) → punto d'innesto per le interazioni per tipo.
- `summarize` / `enriched_top_authors` (`aggregate.py`/`insights.py`) → KPI e Top autori.
- pannello `ConversationTypes`, KPI `Kpi`, `TopAuthorsTable` (D2/Onda 3) → UI.
