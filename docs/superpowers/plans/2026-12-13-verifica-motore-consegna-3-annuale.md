# Verifica del motore — consegna 3 (aggregazioni e vista annuale) — piano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** dimostrare con scenari che il motore rispetta RF-WEB-DASH-GEN-OBB-002 e RF-WEB-DASH-VIS-OBB-001…004 e applicare le due decisioni della consegna (ottile a rango centrato, perimetro degli enti per anno).

**Architecture:** prove di conformità in `backend/tests/conformita/` con marcatore `requisito`; correzioni in `backend/app/reptech/annual.py` (e un aiuto per il perimetro a una data in `analytics.py`), tabella degli ottili in `frontend/src/components/reptech/ReptechAnnual.tsx`; secondo calcolo indipendente della vista annuale in `tests/conformita/ricalcolo.py` confrontato con `annual.annual` e con l'API sui dati dimostrativi e su un piccolo progetto con cambio di perimetro.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React + TS, vitest.

Progetto di riferimento: `docs/superpowers/specs/2026-12-12-verifica-motore-design.md`.
Ramo: `feat/verifica-motore` (solo locale). Nessun push, nessuna unione su `main`.
Nessuna modifica alla struttura dei dati (tabelle, colonne, migrazioni).

Comandi (da `backend/`):
- prove: `../.venv/bin/python -m pytest -o addopts="" -q -p no:warnings <percorsi>`
- tracciabilità: `../.venv/bin/python -m tests.conformita.tracciabilita`
- frontend (da `frontend/`): `npx vitest run <file>`, `npx tsc --noEmit`

## Decisioni da applicare

| Codice | Regola |
|---|---|
| I21 | Ottile a rango centrato: `ottile = max(1, ceil(8·(rango − ½)/n))`, ranghi medi sui pari merito (rango 1 = valore più basso). Esempi: n=1 → 4; n=2 → 2, 6; n=6 (valori distinti crescenti) → 1, 2, 4, 5, 6, 8; n=8 → 1…8; n=9 → 1, 2, 3, 4, 4, 5, 6, 7, 8; n=16 → 1,1,2,2,…,8,8; tutti pari merito (qualunque n) → 4. |
| I22 | Perimetro per anno: per l'anno `y` gli enti sono quelli della versione valida del Dizionario Enti in vigore al 31/12 di `y` (`dictionaries_store.active_upload(db, pid, "enti", date(y, 12, 31))`); se nessuna versione è in vigore a quella data, la più vecchia valida (minimo `effective_from`, poi id). Post, interlocuzioni, totali, mediane, ottili e correlazioni dell'anno solo sugli enti di quel perimetro. Nome e categoria mostrati: dall'ultima versione; se l'ente non c'è più, da quella dell'anno. Il filtro per categoria si applica alla categoria dell'ente nel perimetro dell'anno; il filtro per ente resta per chiave. |

Effetti fuori dal motore: la vista annuale si calcola alla richiesta (nessun dato salvato), quindi
non serve aggiornare `params.RULES_VERSION`; la cache dei pannelli è in memoria e si svuota al riavvio.
Verificare comunque che la chiave di `_cached` cambi quando si carica un nuovo Dizionario Enti
(se no, annotarlo nel resoconto: non correggere senza chiedere).

---

### Task 1: scenari GEN-002, VIS-001, VIS-002, VIS-003 (comportamento già conforme)

**Files:**
- Create: `backend/tests/conformita/test_rf_dash_gen_002.py`
- Create: `backend/tests/conformita/test_rf_dash_vis_001.py`, `test_rf_dash_vis_002.py`, `test_rf_dash_vis_003.py`

Marcatori: `requisito("RF-WEB-DASH-GEN-OBB-002")`, `requisito("RF-WEB-DASH-VIS-OBB-001")` ecc. Una frase
per prova in docstring. Risultati attesi scritti a mano.

Scenari:
- **GEN-002** (aggregazione su enti, categoria, canale, sistema) con `scenari.riga`/`interloc`/`articolo` e `analytics.social`/`analytics.news`:
  - ente A con 3 post utente score −0,8, −0,8, −0,8; ente B con 1 post score 0,4: score medio di sistema = (−2,4+0,4)/4 = −0,5 (non la media delle medie −0,2); conteggi di sistema = somma (4);
  - tempi di risposta: A con 2 interlocuzioni risposte in 10 e 30 minuti, B con 1 in 200: tempo medio di sistema = 80 (non media delle medie 110), usando i campi di `interloc` e la funzione che la pagina Social usa;
  - quota di interlocuzioni con risposta = rapporto di somme;
  - stessa proprietà per canale (filtro `channels`) e per categoria: dove l'aggregazione per categoria passa dal database (filtri di `fetch_rows`), prova su database con `tests/reptech_helpers` (`make_project`, `upload`, `add`) e due enti di categorie diverse;
  - news: score medio di tutela di sistema = media sugli articoli, non media delle medie per ente.
  - Se uno di questi casi fallisce, fermarsi e riportare (è un errore da valutare, non da correggere in silenzio).
- **VIS-001** su `annual.year_block`: per un ente, `posts` = post degli utenti dell'anno (esclusi quelli dell'account dell'ente e i commenti/risposte se la pagina Social non li conta come post: allinearsi alla definizione di `analytics.social` e scriverlo nella docstring), `interlocutions` = post utente con `is_interlocution`; accanto `rapporti` della Banca e `posts_100k`, `interlocutions_100k` = valore·100.000/rapporti a 2 decimali; ente senza dati della Banca → `has_stats` False e valori /100k `None`; prova su database (helper `ENTI` di `tests/test_reptech_annual.py` come esempio) che `annual.annual` per l'anno dei dati restituisca gli stessi conteggi di `analytics.social` per lo stesso anno.
- **VIS-002** su `annual.median`/`year_block`: mediane tra enti di reclami, esposti, ricorsi, interlocuzioni, finanziamenti, raccolta, grezze e /100k; numero pari e dispari di enti; enti senza dati della Banca esclusi dalle mediane grezze dei dati della Banca; la mediana grezza delle interlocuzioni comprende anche gli enti senza dati della Banca (nota N5: comportamento voluto, scriverlo nella docstring).
- **VIS-003** su `annual.per100k`/`year_block`: reclami, esposti, ricorsi ABF e interlocuzioni ogni 100.000 rapporti, 2 decimali (es. 7 reclami su 300.000 rapporti → 2.33); rapporti 0 o assenti → `None`.

- [ ] **Step 1:** scrivere le prove; eseguirle: devono passare tutte. Se una fallisce, fermarsi e riportare.
- [ ] **Step 2:** commit `test: scenari RF-WEB-DASH-GEN-OBB-002 e RF-WEB-DASH-VIS-OBB-001…003`.

### Task 2: VIS-004 — ottile a rango centrato (I21) e perimetro per anno (I22)

**Files:**
- Modify: `backend/app/reptech/annual.py` (`octiles`, `annual`, `year_block`; docstring del modulo)
- Modify: `backend/app/reptech/analytics.py` (nuova `entity_meta_on(db, project_id, on: date)` che usa `dictionaries_store.active_upload` con il ripiego sulla più vecchia; `entity_meta` invariata)
- Modify: `backend/tests/test_reptech_annual.py` (asserzioni degli ottili secondo I21, motivandolo nel commit)
- Modify: `frontend/src/components/reptech/ReptechAnnual.tsx` (tabella degli ottili) e il tipo `AnnualData` dove è definito
- Create: `backend/tests/conformita/test_rf_dash_vis_004.py`

Codice I21:

```python
def octiles(values: dict[str, float]) -> dict[str, int]:
    """Ottile (1…8) di ogni ente nella distribuzione dei valori: 1 = valori più bassi, 8 = più alti.
    Rango centrato (decisione I21): ottile = ceil(8·(rango − ½)/n), minimo 1; i pari merito prendono
    il rango medio. Simmetrico: con n enti distinti il più basso e il più alto stanno a distanza
    uguale dagli estremi; tutti pari merito → 4; un solo ente → 4."""
    keys = list(values)
    ranks = _ranks([values[k] for k in keys])
    n = len(keys)
    return {k: max(1, math.ceil(N_TILES * (r - 0.5) / n)) for k, r in zip(keys, ranks)}
```

Attenzione ai valori in virgola mobile al confine (es. 8·(r−½)/n esattamente intero): calcolare con
frazioni intere per evitare errori, es. `math.ceil(Fraction(N_TILES * (2 * r - 1), 2 * n))` con `r`
trasformato in `Fraction` (i ranghi medi sono multipli di ½).

I22 in `annual.annual`:
- `meta_last = ra.entity_meta(db, pid)`; per ogni `y` in `years`: `meta_y = ra.entity_meta_on(db, pid, date(y, 12, 31))`; `keys_y = sorted(meta_y)` filtrati con il filtro per ente (chiavi) e per categoria (categoria di `meta_y`);
- righe dell'anno: `fetch_rows` con `entities=tuple(keys_y)` (se `keys_y` è vuoto, nessuna riga), stessi filtri di fonte e lingua;
- nomi e categorie: da `meta_last` se presente, altrimenti da `meta_y`;
- nel blocco dell'anno aggiungere `perimeter`: `{"effective_from": "AAAA-MM-GG" | None, "entities": len(keys_y), "not_in_perimeter": [chiavi presenti nel perimetro di almeno uno dei tre anni ma non in questo, ordinate]}`;
- `available_years` invariato.

Frontend (tabella degli ottili): righe = unione degli enti dei tre anni (ordine: quelli dell'anno scelto come oggi, poi gli altri per nome); per un anno in cui l'ente non è nel perimetro la cella mostra «n.p.» con `title="non nel perimetro del Dizionario Enti in quell'anno"`; sotto la tabella una riga di nota quando almeno un anno ha `not_in_perimeter` non vuoto: «n.p. = ente non nel perimetro del Dizionario Enti in vigore al 31/12 di quell'anno». Aggiornare la descrizione dell'ottile nell'intestazione se cita la vecchia formula. Prova vitest se esiste un file di prova per `ReptechAnnual`; altrimenti crearne uno piccolo per la cella «n.p.».

Scenari `test_rf_dash_vis_004.py` (marcatore `RF-WEB-DASH-VIS-OBB-004`):
- ottili puri: tutti gli esempi della tabella I21; ordine dei valori di ingresso indifferente; enti con interlocuzioni /100k `None` senza ottile; anno senza interlocuzioni → nessun ottile (comportamento attuale, mantenuto);
- 9 enti (numero non divisibile per 8) e un ente senza dati della Banca su `year_block`;
- confronto: `annual.annual` restituisce l'anno scelto e i due precedenti, ognuno con i propri ottili;
- perimetro su database: Dizionario Enti v1 (in vigore dal 2024-01-01) con enti xyz, abc, old; v2 (in vigore dal 2026-01-01) con xyz, abc, new. Per il 2026: anni 2024, 2025 con xyz, abc, old (new «n.p.»), 2026 con xyz, abc, new (old «n.p.»); i post di `old` del 2025 contano nei totali del 2025; i post di `new` non compaiono nel 2024–2025; nome di `old` preso da v1. Per creare versioni con date di decorrenza nel passato usare la funzione di `dictionaries_store` che salva il caricamento (vedi come lo fanno `tests/reptech_helpers.upload` e le prove esistenti sulla storicizzazione del dizionario, es. `grep -rn effective_from backend/tests`), impostando `effective_from` direttamente sulla riga `DictionaryUpload` se non c'è un parametro.
- report annuale per ente (`reports._entity_report`) e qualunque altro uso di `annual.annual`: cercarli (`grep -rn "annual(" backend/app`) e controllare che restino coerenti; nessuna modifica se non necessaria.

- [ ] **Step 1:** scenari; eseguirli: falliscono solo i casi I21 e I22.
- [ ] **Step 2:** implementare backend; aggiornare `tests/test_reptech_annual.py`.
- [ ] **Step 3:** frontend e prova vitest; `npx tsc --noEmit`.
- [ ] **Step 4:** prove `tests/conformita tests/test_reptech_annual.py tests/test_reptech_reports*.py` e le prove dell'API annuale (`grep -rln "/annual" backend/tests`) verdi.
- [ ] **Step 5:** commit `feat: vista annuale con ottile a rango centrato (I21) e perimetro degli enti per anno (I22)`.

### Task 3: ricalcolo indipendente della vista annuale e tracciabilità

**Files:**
- Modify: `backend/tests/conformita/ricalcolo.py` (sezione annuale)
- Create: `backend/tests/conformita/test_ricalcolo_annuale.py`
- Modify: `backend/tests/conformita/tracciabilita.py` (`ATTESI_DASH = ["RF-WEB-DASH-GEN-OBB-002"] + [f"RF-WEB-DASH-VIS-OBB-{n:03d}" for n in range(1, 5)]`, `ATTESI = ATTESI_SOCIAL + ATTESI_NEWS + ATTESI_DASH`) e `test_tracciabilita.py` se conta i requisiti

Vincoli: nessun import da `analytics`, `indicators`, `annual`, `interlocutions`, `exclusions`,
`core/sources`, `dictionaries_store`; solo `app.models` e la libreria standard (`statistics.median`,
`math`, `fractions`); righe grezze dal database; cicli semplici.

- `perimetro(db, pid, anno)`: versioni valide e non cancellate del Dizionario Enti, quella con `effective_from` ≤ 31/12 più recente (poi id maggiore), altrimenti la più vecchia; chiavi, nomi, categorie.
- `annuale(db, pid, anno)`: per ogni ente del perimetro: post degli utenti dell'anno (stessa definizione verificata nel Task 1: non spam, non duplicati, non esclusi, ruolo utente, tipo post, ente nel perimetro), interlocuzioni, dati della Banca da `EntityStats` dell'anno, valori /100k a 2 decimali, mediane con `statistics.median` arrotondate a 2 decimali, ottili con la formula I21 riscritta (ranghi medi propri), Spearman riscritta (Pearson sui ranghi, 3 decimali, `None` sotto 3 enti o varianza nulla).
- Confronto in `test_ricalcolo_annuale.py`: (a) sul piccolo progetto con cambio di perimetro del Task 2; (b) sui dati dimostrativi (fixture `demo` di `tests/conformita/conftest.py`) per ogni anno disponibile, contro `annual.annual` e contro GET `/projects/{pid}/reptech/annual?year=…`. In caso di differenza riportare anno, ente, indicatore e i due valori.

- [ ] **Step 1:** ricalcolo + confronti verdi.
- [ ] **Step 2:** tracciabilità con i requisiti della dashboard: tutti «ok»; requisiti social e news ancora «ok».
- [ ] **Step 3:** commit `test: secondo calcolo indipendente della vista annuale; tracciabilità RF-WEB-DASH-GEN-OBB-002 e VIS-OBB-001…004`.

### Task 4: documentazione

**Files:** `docs/reptech/servizio.md` (nuova sezione «Dopo l'aggiornamento della vista annuale»: ottile a rango centrato con esempi; perimetro per anno; «n.p.»; i numeri cambiano subito alla pubblicazione, senza ricalcolo), guida utente `backend/app/service/manuals/user.md` e guida in linea `backend/app/help/defaults.py` se descrivono ottili o perimetro (cercare «ottil» e «perimetro»): **non modificarle**; elencare le frasi da cambiare nel rapporto finale (servono l'approvazione dell'utente).

- [ ] **Step 1:** testi aggiornati in `servizio.md`, nessun riferimento al testo del capitolato oltre ai codici dei requisiti.
- [ ] **Step 2:** commit `docs: vista annuale, ottile a rango centrato e perimetro per anno`.

### Task 5 (coordinatore): chiusura

- [ ] prove complete backend e frontend, `tsc`, build;
- [ ] confronto sui dati dimostrativi prima/dopo (ottili per anno);
- [ ] controllo a schermo della vista annuale;
- [ ] resoconto della consegna fuori dal repository; messaggio all'utente.
