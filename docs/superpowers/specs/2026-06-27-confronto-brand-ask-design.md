# Confronto brand in "Chiedi ai dati" (onda ⑤ di 5 feedback test)

**Data:** 2026-06-27
**Branch previsto:** `confronto-brand-ask` (off `main` @ `7453ed1`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Ultima onda dei feedback dal test utente (#6): quando la domanda in "Chiedi ai dati" cita **più brand**, restituire un **confronto** (volume + sentiment + share of voice) tra di essi, oltre alla risposta narrativa.

**Decisioni (brainstorm):**
- **Brand individuati dall'LLM** dalla domanda (estendo l'estrazione filtro esistente con `brands: [str]`); match a confine di parola sul testo (riuso onda ③).
- **Metriche per brand:** volume, **share of voice** (% del volume sul totale dei brand confrontati), ripartizione sentiment (pos/neu/neg).
- **Presentazione:** **tabella** calcolata dal backend + **commento narrativo LLM** che cita quei numeri.
- **Brand con 0 menzioni:** mostrati comunque (volume 0, SoV 0 — onesto). **Cap a 6 brand.**

**In scope:** estensione LLM #1 (estrazione brand), helper puro `brand_comparison`, arricchimento contesto per LLM #2, campo `comparison` nella response, tabella nel frontend.

**Fuori scope (YAGNI):** nessun confronto per-brand su indici/canali/temi (solo volume+sentiment+SoV); nessun alias-brand sofisticato (keyword = nome del brand); export/PPTX non toccati; M5.

## 2. Architettura

> **Single-shot esteso, numeri deterministici dal backend.** Si riusa il flusso `POST /projects/{id}/ask` (estrai-filtro → fetch-righe → contesto → risposta). I numeri del confronto sono calcolati **in-memory** sulle righe già caricate da `_fetch_rows`, riusando il matcher word-boundary dell'onda ③ (`assign_themes`) e `summarize`. L'LLM **non** produce numeri: li riceve nel contesto e li cita. Scartati: endpoint dedicato (romperebbe il single-shot); calcolo SQL per-brand (le righe sono già in RAM; `assign_themes` garantisce parità col drill-down).

## 3. Backend

### 3.1 Estrazione brand (LLM #1)
`AskGenerator.extract_filter(question, channels, date_min, date_max, model=None)` oggi ritorna `{from, to, channel}`. **Estensione:** ritorna anche `brands: list[str]` (i brand citati nella domanda; lista vuota se nessuno/uno). Il prompt IT chiede di elencare i brand/entità da confrontare se la domanda li mette a confronto. `_coerce_filter` coerce anche `brands` (lista di stringhe, default `[]`). `FakeAskGenerator` ritorna il `brands` configurato nel suo `filter` (default `[]`).

### 3.2 Validazione brand
Nuovo `_validate_brands(raw: list) -> list[str]` in `app/api/ask.py`: tiene solo stringhe non vuote (trim), **dedup case-insensitive** (preserva la prima forma vista), **cap a 6**. Indipendente dalla validazione canale/data esistente.

### 3.3 Helper puro `brand_comparison`
Nuovo modulo `app/metrics/brands.py`:
```
brand_comparison(rows: list[dict], brands: list[str]) -> list[dict]
```
- Costruisce un'entry per brand: `{"id": f"brand{i}", "name": brand, "keywords": [brand]}` (id indicizzato → niente collisioni di slug; `_compile_matchers` fa già `re.escape` sulle keyword).
- **Un solo passaggio** `assign_themes(rows, entries)` → `by_brand` (match a confine di parola, case-insensitive; un post che cita due brand conta per entrambi — corretto per la SoV).
- Per brand: `s = summarize(rows_brand)` → `volume = s["total_mentions"]`, `sentiment = s["sentiment_breakdown"]` (riuso totale, soglie identiche al resto).
- **Share of voice:** `total = Σ volume`; `share_of_voice = round(volume/total*100, 1)` se `total>0` altrimenti `0.0`.
- Ritorna lista ordinata per `volume` desc (tie → `brand` asc, deterministico): `[{"brand": str, "volume": int, "share_of_voice": float, "sentiment": {"positive","neutral","negative","unknown"}}]`.
- `brands` vuoto → `[]`.

### 3.4 Endpoint
`POST /projects/{project_id}/ask` (`app/api/ask.py`), modifiche additive:
- Dopo `validate_filter`, calcola `brands = _validate_brands(extracted.get("brands", []))`.
- Dopo `_fetch_rows`, se `len(brands) >= 2` e righe presenti: `comparison = brand_comparison(rows, brands)`, e iniettalo nel contesto: `ctx["brand_comparison"] = comparison` (così LLM #2 lo cita). Altrimenti `comparison = None`.
- Corto-circuito fetta vuota invariato (nessuna LLM call; `comparison = None`).
- Response estesa: `{"answer", "used_filter", "caveats", "comparison": comparison_or_null}`.
- 502 su errori LLM invariato.

## 4. Frontend

- **`api.ts`**: `interface BrandComparisonRow { brand: string; volume: number; share_of_voice: number; sentiment: { positive: number; neutral: number; negative: number; unknown: number } }`; `AskResult` guadagna `comparison: BrandComparisonRow[] | null`.
- **`AskPanel.tsx`**: quando `result.comparison` è presente (non null, ≥1 riga), sopra il testo della risposta renderizza una **tabella compatta**: per riga → nome brand, **volume** (tabular-nums), **SoV %**, e una **barra sentiment** pos/neu/neg (riuso il pattern barra di `ThemeCard`: tre `<span>` con `bg-pos/bg-neu/bg-neg` larghi in proporzione su pos+neu+neg). Header "Confronto brand". Sotto, il commento narrativo (`result.answer`) come ora.
- Helper puro testato `lib/sov.ts` opzionale per la larghezza barra (o calcolo inline da pos/neu/neg). Niente nuove dipendenze.

## 5. Testing

- **Backend pytest (puro `brand_comparison`):** righe con testi che citano "Eni"/"Enel" (incl. un post che cita entrambi, e uno che non matcha nessuno) → volumi attesi, **SoV somma a 100%**, sentiment per brand corretto; brand con 0 match → `volume 0, share_of_voice 0.0`; `brands=[]` → `[]`; ordinamento per volume desc.
- **Backend pytest (endpoint, `FakeAskGenerator`):** fake con `brands:["Eni","Enel"]` → `comparison` popolata (2 righe) e iniettata nel contesto passato a `answer`; fake con `brands:["Eni"]` (1 solo) → `comparison` `null`; fake senza brand → `null`; fetta vuota → corto-circuito, `comparison null`, nessuna LLM call; rispetta i filtri.
- **Frontend vitest/build:** eventuale `lib/sov` (larghezze barra / formattazione %); `AskPanel` con/senza `comparison` verificato via `npm run build`; `api.test` per il nuovo tipo se utile.
- **e2e Playwright (Docker su, project 9):** in "Chiedi ai dati" una domanda tipo "confronta Eni e Enel" → compare la **tabella confronto** (volumi, SoV, barre sentiment) calcolata dal backend anche senza chiave LLM (il commento narrativo richiede la chiave). Screenshot.

## 6. Note di metodo / rischi

- **Numeri mai dall'LLM:** la tabella è 100% backend; l'LLM riceve `brand_comparison` nel contesto e lo commenta — coerente col principio di ask-your-data (numeri pre-calcolati, niente invenzioni).
- **Overlap brand:** un post che cita due brand conta per entrambi (multi-label di `assign_themes`); la SoV è la quota sul **totale dei volumi dei brand** (somma 100% per costruzione anche con overlap) — definizione standard di share of voice.
- **Match keyword = nome brand:** semplice e prevedibile (word-boundary, case-insensitive). Niente fuzzy/alias in questa onda; se servirà, onda successiva.
- **Trigger ≥2 brand:** con <2 brand il comportamento è quello attuale (nessuna `comparison`), additivo e retro-compatibile.
- **Cap 6 / dedup:** evita fan-out e doppioni; cap silenzioso (i brand oltre il 6° sono ignorati — accettabile per una domanda di confronto).
- **`brand_comparison` puro:** nessun accesso DB, opera sulle righe già caricate; testabile in isolamento; riusa `assign_themes`+`summarize` (DRY, parità garantita).

## 6bis. Estensione "perché del sentiment" per brand (post-test utente)

**Richiesta utente (durante l'e2e):** «avere maggiori commenti sul contenuto, es. *perché* negativo/positivo/neutro per i brand confrontati». Scelta: estendere **ora** il confronto con i **driver** del sentiment per brand.

- **Backend — `brand_comparison` arricchito** (stesso file, additivo). Per ogni brand, sulle sue righe già matchate:
  - `drivers: {negative: [≤3 term], positive: [≤3 term]}` = i termini dominanti nei post **negativi** (`sentiment < -0.33`) e **positivi** (`sentiment > 0.33`) via `word_cloud` (riuso; stopword IT/EN), **escludendo le parole del nome del brand** (sono in ogni post matchato → non sono "driver"). `word_cloud(subset, top_n=6)` poi filtro le parole-brand e prendo le prime 3.
  - `examples: {negative: str|null, positive: str|null}` = il post **più estremo** per polarità (min/max `sentiment`, tie → `reach` desc), testo troncato a 140 char (`…`).
  - Già iniettato nel contesto (`ctx["brand_comparison"]`) → l'LLM commenta il *perché* citando driver/esempi (numeri e contenuti sempre dal backend).
- **Frontend — `AskPanel`**: sotto la barra sentiment di ogni brand, righe compatte: «**negativi:** term · term · term» (tono neg) e «**positivi:** …» (tono pos), più il post di esempio in corsivo tra virgolette. Mostrate solo se presenti.
- **Tipi:** `BrandComparisonRow` guadagna `drivers` ed `examples`.
- **Test:** `brand_comparison` (driver neg/pos esclusi i token del brand; esempio = post più estremo per polarità; brand senza neg/pos → liste vuote / esempi null); frontend via build.
- **Fuori scope:** grafici/torte aggiuntivi e commenti su *tutte* le analisi → onda successiva dedicata (idea utente più ampia).

## 7. Riuso esistente

- `assign_themes`/`_compile_matchers` (`app/metrics/themes.py`) → match brand a confine di parola (parità col drill-down).
- `summarize` (`app/metrics/aggregate.py`) → volume + sentiment per brand.
- flusso `extract_filter`/`validate_filter`/`build_qa_context`/`AskGenerator`/`FakeAskGenerator` (`app/ai/ask.py`, `app/api/ask.py`) → estensione additiva.
- pattern barra sentiment di `ThemeCard`, `AskPanel`/`askData`/`AskResult` (`api.ts`) → UI.
