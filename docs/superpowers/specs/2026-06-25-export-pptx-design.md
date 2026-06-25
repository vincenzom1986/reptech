# Export PPTX — deck di presentazione del report

**Data:** 2026-06-25
**Branch previsto:** `export-pptx` (off `main` @ `3b3d8d9`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Chiudere il residuo M4: generare una **presentazione PowerPoint (.pptx)** del report di un progetto, come deliverable per stakeholder/clienti — un deck pronto da presentare con KPI, sentiment, volume, canali, indici, temi, top autori e l'insight AI, rispettando i filtri correnti (data/canale).

**In scope:** dipendenza `python-pptx`, funzione pura `build_deck`, endpoint `GET /export.pptx`, link nel tab Report. Grafici **nativi** (editabili in PowerPoint).

**Fuori scope:** template/branding aziendale ricco (solo accento Violet leggero); export di immagini/matplotlib (si usano i grafici nativi di python-pptx); scelta del set di slide a runtime (deck fisso).

**Decisioni (brainstorm):** deck **completo** (~8-9 slide), **grafici nativi** (non immagini), slide **Temi** e **Insight AI** condizionali.

## 2. Architettura

- **Dipendenza:** `python-pptx>=0.6` in `requirements.txt` (pure-Python, nessuna dipendenza nativa; installato nel venv; immagine verify ricostruita).
- **`app/exports/pptx.py`** — funzione **pura** `build_deck(rows: list[dict], config: dict, project_name: str, period: dict, insight: dict | None = None, taxonomy: list[dict] | None = None) -> bytes` (`period` = `{from, to, channel}`). Riusa le funzioni esistenti — `summarize`, `post_type_breakdown`, `weekly_volume`, `visibility_index`/`reputational_impact_index` (via `daily_visibility_components`), `theme_breakdown` (solo se `taxonomy`) — e costruisce le slide con `python-pptx` (`CategoryChartData` + `slide.shapes.add_chart` per i grafici nativi). Specchio architetturale di `app/exports/excel.py` (funzione pura → bytes).
- **Endpoint** `GET /projects/{id}/export.pptx` in `app/api/output.py` (specchio di `export_xlsx`): `_require_project` → `_fetch_rows(frm, to, channel)` → `config = _get_or_seed_config(...).config` → ultimo `AiInsight` (`db.query(AiInsight)...`) → ultima tassonomia (`_latest_taxonomy` da `app.api.themes`) → `build_deck(...)` → `Response(content=..., media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation", headers={Content-Disposition: attachment; filename="project-{id}.pptx"})`.
- Accento Violet `#7C3AED` (= `--primary` hsl 262 83% 58%) su titoli/barre; layout title+content standard.

## 3. Slide (contenuto · grafico · sorgente)

| # | Slide | Contenuto | Grafico | Condizione |
|---|---|---|---|---|
| 1 | Title | nome progetto · "Report di analisi" · periodo+canale · data | — | sempre |
| 2 | Panoramica | Mentions, Reach, Interazioni, split sentiment | KPI testuali | sempre |
| 3 | Sentiment | distribuzione pos/neu/neg | torta | sempre |
| 4 | Volume nel tempo | `weekly_volume` (settimana→volume) | barre | sempre |
| 5 | Canali | `channel_breakdown` (top ~10) | barre | sempre |
| 6 | Indici | Visibilità, Impatto Reputazionale, copertura | testo | sempre |
| 7 | Temi | top temi: nome · volume · share · sentiment | tabella | se `taxonomy` |
| 8 | Top autori | handle · mentions · pos/neg · interazioni medie | tabella | sempre |
| 9 | Insight AI | summary + temi + raccomandazioni | bullet | se `insight` |

- **0 righe** (filtri senza dati): deck con la sola Title + una slide-nota "Nessun dato per i filtri selezionati" (nessun crash, nessun grafico vuoto).
- I numeri vengono SEMPRE dalle nostre funzioni pure (coerenti con dashboard/export esistenti).

## 4. Frontend / UX

- **`api.ts`:** estendo il tipo del parametro `kind` di `exportUrl(projectId, kind, filters)` da `"csv" | "xlsx"` a `"csv" | "xlsx" | "pptx"`. La funzione costruisce già `/export.${kind}${qs(filters)}` — nessuna nuova funzione.
- **`ExportPanel.tsx`** (tab Report): aggiungo un link **"Esporta PPTX"** (icona lucide `Presentation`) accanto a Excel/CSV → `exportUrl(projectId, "pptx", filters)`. Stesso pattern/stile dei link esistenti; rispetta i filtri correnti.
- Nessuna nuova dipendenza frontend.

## 5. Testing

- **Backend pytest** (cuore, no rete):
  - `build_deck` (puro): ritorna `bytes` non vuoti che si **aprono come PPTX valido** (`Presentation(io.BytesIO(data))`), con il **numero di slide atteso** per il deck completo (con insight+taxonomy → 9; senza → 7); **0 righe → deck minimale** (Title + nota) senza crash. Verifica che le slide condizionali compaiano/spariscano correttamente.
  - Endpoint `GET /projects/{id}/export.pptx` → 200, `content-type` `…presentationml.presentation`, body non vuoto; rispetta i filtri (`from/to/channel`).
- **Frontend vitest/build**: `api.test.ts` per `exportUrl(7, "pptx", {from:"2026-05-01"})` → `/api/projects/7/export.pptx?from=2026-05-01`; `ExportPanel` verificato via `npm run build`.
- **e2e Playwright** (manuale): ricostruito il backend verify (con `python-pptx`), scarico il `.pptx` dal Report di un progetto con dati e verifico che si apra (200 + file valido, slide presenti).

## 6. Note di metodo / rischi

- **Grafici nativi vs look dell'app:** i grafici PPTX nativi (torta/barre) sono editabili in PowerPoint ma non replicano esattamente lo stile Recharts; accettato (priorità: deck modificabile, niente matplotlib/immagini).
- **Slide condizionali:** Temi e Insight AI compaiono solo se esistono una tassonomia generata / un insight salvato; il deck resta coerente senza di esse.
- **Insight AI:** si usa l'ultimo `AiInsight` salvato per il progetto (non se ne genera uno nuovo nell'export — niente chiamata LLM nell'endpoint).
- **Performance:** `build_deck` riusa le aggregazioni on-the-fly (come `export.xlsx`); su 57k è paragonabile all'export Excel esistente.

## 7. Riuso esistente (riepilogo)

- `summarize`/`post_type_breakdown`/`weekly_volume`/indici/`theme_breakdown`/`interactions` → contenuto delle slide.
- `_fetch_rows`/`_get_or_seed_config`/`_require_project` + `_latest_taxonomy` (themes) + `AiInsight` → endpoint.
- pattern di `app/exports/excel.py` (funzione pura → bytes) + `export_xlsx` (Response) → struttura.
- `exportUrl` + `ExportPanel` (tab Report) → UI.
