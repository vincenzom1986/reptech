# Onda 2 — Intelligenza tematica (clusterizzazione temi + segnali deboli)

**Data:** 2026-06-24
**Branch previsto:** `onda2-intelligenza-tematica` (off `main` @ `8986b8c`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Dare all'utente una **mappa dei temi** del dataset (di cosa si parla, con volume + sentiment + trend per tema) e, costruiti sopra, i **segnali deboli**: temi a basso volume ma rilevanti (molto negativi, in crescita o ad alto engagement) — early warning.

**In scope (questa onda):**
- Clusterizzazione tematica delle mention.
- Segnali deboli derivati dai temi.
- Nuova sezione Dashboard **"Temi"**.

**Fuori scope (rimandato a mini-onda successiva):**
- Engagement-earned post-vs-reply (richiede un campo "tipo post" oggi assente nello schema — derivazione da `media_type`/`raw`). Ortogonale, separato di proposito.

**Vincoli noti:**
- Deve scalare **oltre ~57k mention** (l'utente lo ha richiesto esplicitamente).
- "Niente embedding infra" (nessun servizio di embedding/vector DB da introdurre).
- Riuso del Layer LLM esistente (LiteLLM provider-agnostic) e del selettore modello dell'Onda 1.

## 2. Approccio scelto

**LLM induce la tassonomia + assegnazione keyword deterministica.** Spettro valutato in brainstorm: (a) solo keyword/co-occorrenza, (b) ibrido keyword+LLM-rinomina, (c) **LLM-induce-tassonomia + assegnazione** ← scelto. Motivazione: temi di business **top-down** coerenti e leggibili (stile Brandwatch), e costo LLM **costante** rispetto alla dimensione del dataset.

Due fasi disaccoppiate, sullo stesso principio dell'app esistente (metriche cheap + sottile strato LLM, come `digest`→`insight`):

### Fase A — Induzione tassonomia (LLM, costo costante)
- Campione **stratificato** di mention con **cap fisso** (default ~400: mix per bucket sentiment + alta reach + recenti, estendendo `select_text_sample` in `app/ai/digest.py`), testo troncato (~280 char).
- **Una sola** chiamata LLM → 8–15 temi di business: `{id, name (IT leggibile), description (1 frase), keywords[] (lemmi/varianti IT+EN per il match)}`.
- Costo **indipendente** dalla dimensione del dataset (57k o 500k → sempre ~400 testi). È ciò che soddisfa il vincolo di scala.
- Modello LLM scelto col selettore dell'Onda 1 (`/ai/models` + `complete(model=...)`). Id sconosciuto → 502 (come Onda 1; nessuna whitelist).
- Astrazione generatore in `app/ai/themes.py`: protocollo `ThemeGenerator` + `LiteLLMThemeGenerator` (usa `complete`) + `FakeThemeGenerator` (test), specchio di `app/ai/insight.py`. Coercizione difensiva della risposta JSON (id/name/keywords sempre presenti), come `_coerce` in `insight.py`.

### Fase B — Assegnazione + metriche (deterministica, on-the-fly, O(n))
- Per ogni tema si compila un'alternation regex delle sue keyword (word-boundary, accent/case-insensitive).
- **Una sola passata** sulle righe filtrate: ogni mention → temi che matcha (**multi-label**: può appartenere a più temi; chi non matcha → "Non classificato"). Nella stessa passata: volume, split sentiment, reach/engagement, canale trainante, **trend settimanale** per tema.
- **Trend / delta per tema**: riuso di `previous_window` (pattern Onda 1) — assignment eseguito anche sulla finestra precedente → `delta_volume_pct` per tema (`null` senza periodo precedente). Alimenta il segnale "in crescita".
- Cambiare i filtri (data/canale) ri-esegue **solo** la Fase B (cheap), **non** l'LLM.

### Scala oltre 57k
La Fase B è O(n) in un'unica passata regex; `_fetch_rows` carica già solo le colonne servite (fix perf D2). Path di escalation documentato per dataset molto grandi: spingere match + aggregazione lato SQL (ILIKE / full-text `tsvector`), coerente con la nota perf D2. Per ora la passata Python singola è sostenibile. Il campione della Fase A resta a cap fisso → l'LLM non scala col dataset.

## 3. Persistenza — nuova tabella `project_themes`

La tassonomia è **stato generato** (artefatto LLM rigenerabile, dev'essere stabile tra cambi di filtro e tra finestra corrente/precedente), quindi persistita.

```
project_themes
  id           PK
  project_id   FK -> projects.id (index)
  themes       JSON     # [{id, name, description, keywords[]}]
  sample_size  Integer  # n. mention campionate in Fase A
  model        Text     # id modello LLM usato
  created_at   DateTime(tz)
```
- Si rigenera col pulsante "Genera/Aggiorna temi" (nuova riga → l'ultima per `created_at` è quella attiva; storico conservato).
- Migrazione **Alembic** (6ª versione). Modello importato in `app/models/__init__.py` perché i test SQLite `create_all` lo creino.

## 4. API

- **`POST /projects/{id}/themes/generate?model=`** → Fase A. Campiona, chiama LLM, salva in `project_themes`, ritorna la tassonomia + meta (`generated_at`, `model`, `sample_size`). Unico endpoint con costo LLM. Modello sconosciuto → 502.
- **`GET /projects/{id}/themes?from&to&channel`** → Fase B. Carica l'ultima tassonomia, esegue assignment + metriche su righe filtrate (corrente **e** finestra precedente), ritorna temi arricchiti + segnali deboli + meta. Senza tassonomia → `{ "needs_generation": true, "themes": [], ... }`.

**Modello dati per tema (risposta `GET /themes`):**
```json
{
  "id": "ritardi-consegna",
  "name": "Ritardi di consegna",
  "description": "Lamentele su tempi e affidabilità delle spedizioni",
  "volume": 1240,
  "share": 0.21,
  "sentiment": { "pos": 90, "neu": 310, "neg": 840 },
  "sentiment_score": -0.42,
  "delta_volume_pct": 18,
  "trend": [{ "week_start": "2026-05-01", "volume": 0 }],
  "reach_sum": 0,
  "engagement_avg": 0.0,
  "top_channel": "X/Twitter",
  "weak_signal": { "is": true, "reasons": ["emerging", "very_negative"] }
}
```
A livello di risposta: `meta` (taxonomy `generated_at`/`model`/n. temi) e i conteggi `classified` / `unclassified` / `total` (trasparenza sulla copertura).

## 5. Segnali deboli

Tema **a basso volume ma rilevante / emergente**. Il cuore del segnale debole è l'**emergenza polarity-neutral**: un tema oggi piccolo ma in crescita che *potrebbe avere rilevanza in futuro*, **positivo o negativo**. Pensato per la **ricerca per tema** (non solo brand monitoring): la negatività è una lente *opzionale*, non il criterio primario. Regole **deterministiche** sui metrici del tema, con **soglie configurabili** in `index-config` (stesso pattern/validazione di `peak_sensitivity`).

- **Pre-condizione (debole):** `share < max_share` (default `0.05` delle classificate).
- **AND almeno uno** dei marcatori:
  - **emergente** (`emerging`) — **marcatore primario, neutro rispetto al sentiment**: `delta_volume_pct > growth_threshold` (default `50`) vs periodo precedente. Cattura sia temi positivi che negativi in crescita.
  - **molto negativo** (`very_negative`) — marcatore *aggiuntivo* (ottica brand): `sentiment_score < neg_threshold` (default `-0.4`).
  - **alto engagement** (`high_engagement`) — marcatore *aggiuntivo*: `engagement_avg` nel top quartile rispetto agli altri temi.

**Ranking & enfasi (`focus`).** Cosa viene *flaggato* non dipende dal focus; cambia solo l'ordinamento del blocco:
- `focus: "emergent"` (**default**): ordina per entità dell'emergenza (`delta_volume_pct`); il sentiment è un **tag descrittivo** (▲ verde / ▼ rosso), non una penalità. Un tema **positivo** in forte crescita compare in cima.
- `focus: "brand"`: ri-pesa la negatività nel punteggio di ordinamento (utile per il monitoraggio reputazionale).

Ogni tema porta `weak_signal {is, reasons[]}`. La UI mostra in cima un blocco **"Segnali deboli"** con i 3–5 temi flaggati, ordinati secondo `focus`.

**Config in `index-config`** (nuova chiave `weak_signal`, validata in `_validate_config` come `peak_sensitivity` — numeri nei range attesi, `focus` ∈ {`emergent`,`brand`}):
```json
"weak_signal": { "max_share": 0.05, "growth_threshold": 50, "neg_threshold": -0.4, "focus": "emergent" }
```
Retro-compatibilità: config esistenti senza la chiave `weak_signal` usano i default (lettura con `.get(...)`, nessuna migrazione del JSON config).

> **Futuro (non in questa onda):** rilevare l'emergenza anche *dentro* la finestra (accelerazione sul trend settimanale, non solo delta vs periodo precedente) per anticipare i temi nascenti prima ancora che superino `growth_threshold`.

## 6. Frontend / UX

Nuova voce di navigazione **"Temi"** (`Section = "dati" | "dashboard" | "report" | "temi"` in `Sidebar.tsx`; titolo in `App.tsx`; icona lucide). Componenti in `frontend/src/components/themes/`:

- **`ThemesPanel`** (orchestratore):
  - `needs_generation` → empty-state con **"Genera temi"** + selettore modello (riuso `<select>` a fasce dell'InsightPanel, Onda 1).
  - Altrimenti: **Header** (meta tassonomia + "Aggiorna temi" + riga copertura "X di Y mention classificate · Z% non classificate"); **blocco "Segnali deboli"** in cima (3–5 card; `emerging` etichettato "Tema emergente" con freccia di crescita ↗ e tag sentiment **descrittivo** ▲/▼, neutro; `very_negative`/`high_engagement` con relativo colore/icona); **Mappa dei temi** (lista card ordinabili per volume/negatività/crescita: nome + barra volume + chip split sentiment + sparkline trend + badge delta + canale trainante); **drill-down** (top 3–5 post di esempio del tema su espansione).
- **Riuso:** `lib/deltaFormat` (Onda 1), `lib/sentimentTone` (cut-2), Card/Skeleton/empty (D1), Recharts (D2), selettore modello (Onda 1). Nessuna nuova dipendenza.
- La "ruota dei topic" (treemap/donut) è opzione visiva **secondaria**, non blocca l'MVP (lista come primaria, più scannabile).

## 7. Testing

- **Migrazione Alembic** per `project_themes` + import in `app/models/__init__.py`.
- **Backend pytest** (no LLM reale): funzioni pure di **assignment** e **weak-signal** su righe-fixture + tassonomia-fixture → multi-label, conteggio non-classificate, `delta` vs finestra precedente, ogni regola di segnale debole (incluso un tema **positivo** a basso volume in crescita → flaggato `emerging`, a riprova della neutralità di polarità), ordinamento per `focus` (`emergent` vs `brand`), validazione soglie (range numerici + `focus` ammessi). Generazione tassonomia dietro **`FakeThemeGenerator`** (come `FakeInsightGenerator`/`FakeMappingSuggester`, sovrascritto in `conftest.py`). Endpoint: `generate` (persiste), `get` (stato `needs_generation` e con-tassonomia), modello sconosciuto → 502.
- **Frontend vitest**: card tema, blocco segnali deboli, empty-state, riga copertura, riuso `deltaFormat`.
- **e2e Playwright** (manuale, da convenzione): genera temi → pannello popolato.

## 8. Note di metodo / rischi

- **Copertura ("non classificate"):** l'assegnazione keyword non cattura le parafrasi senza keyword → una quota di mention resta "Non classificata". Esposta esplicitamente nei conteggi e in UI (trasparenza, non nascosta). Mitigazione: keyword ricche IT+EN dalla Fase A; in futuro, fallback semantico.
- **Multi-label:** una mention può contribuire a più temi → la somma dei volumi dei temi può superare il totale classificato. Scelta deliberata (più onesta per social). `share` calcolato su mention classificate.
- **Stabilità del trend:** delta corrente-vs-precedente usa la **stessa** tassonomia per entrambe le finestre (eseguito in un'unica richiesta `GET /themes`), quindi confronto coerente.
- **Costo/latenza:** solo `POST /generate` chiama l'LLM (raro, on-demand); `GET /themes` è deterministico e cheap. Coerente con l'architettura on-the-fly esistente.

## 9. Riuso esistente (riepilogo)

- `select_text_sample` (digest) → campionamento Fase A.
- `complete(model=...)` + `/ai/models` (Onda 1) → chiamata e scelta modello.
- `previous_window` (Onda 1) → delta per tema.
- `_bucket_sentiment`, `_num`, `week_start`, pattern delle funzioni pure (`insights.py`) → metriche per tema.
- `index-config` (validazione `peak_sensitivity`) → soglie segnali deboli.
- `deltaFormat`, `sentimentTone`, Card/Recharts/empty, selettore modello → UI.
