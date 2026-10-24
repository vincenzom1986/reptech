# Audit "cosa togliere" — Research.Insight

**Data:** 2026-10-23 · **Tipo:** sola lettura (nessuna modifica al codice) · **Documenti collegati:** [Requisiti funzionali](04-requisiti-funzionali.md) · [PRD](01-PRD.md)

Legenda proposte: **Togliere** · **Unire** · **Nascondere** (dietro un'opzione) · **Rivedere** · **Tenere**

---

## 1. Codice

### Come è stato controllato

- **File frontend orfani:** uno script ha letto tutti gli `import` di `frontend/src` (alias `@/` e percorsi relativi) e ha elencato i file che nessuno importa. Poi `grep` ha confermato che nessun file cita quei nomi.
- **Endpoint senza chiamante:** confronto tra lo schema `GET /openapi.json` (107 percorsi) e le stringhe di `frontend/src`. I candidati trovati erano tutti costruiti al volo (`export.${kind}` in `api.ts:431`, `rtGet` in `api.ts:1029`, `srcJson` in `api.ts:1241`), quindi **nessun endpoint risulta orfano**.
- **Funzioni di `api.ts` non usate:** nessuna.
- **Dipendenze:** ogni pacchetto di `package.json` e `requirements.txt` è stato cercato negli import.
- **Test senza verifiche:** analisi AST (Python) e ricerca di `expect(` (frontend). L'unico candidato, `test_config_check.py:29`, è valido: controlla che la funzione non sollevi errori.

### Risultati

| Elemento | Prova | Proposta | Rischio |
|---|---|---|---|
| `frontend/src/components/ProjectsPanel.tsx` (70 righe) | Nessun import nel frontend (script orfani + grep vuoto). CLAUDE.md: "sostituito da `ProjectSwitcher`" | **Togliere** | Nessuno: non viene mai caricato |
| `components/dashboard/TrendChart.tsx` (21), `ChannelChart.tsx` (22), `TopList.tsx` (20) | Nessun import; sostituiti dai pannelli D2 (`VolumePeaks`, `ChannelList`, `RankedBarList`) | **Togliere** | Nessuno |
| `components/ui/select.tsx` (159), `tabs.tsx` (53), `separator.tsx` (29) | Nessun import. Sono gli **unici** utilizzatori di `@radix-ui/react-select`, `react-tabs`, `react-separator` | **Togliere** i 3 file **e** le 3 dipendenze in `package.json` | Basso: se in futuro servono, `npx shadcn add` li rigenera |
| `@fontsource/inter`, `tailwindcss-animate` | Zero import `.ts`, ma usati in `src/index.css:1-4` e `tailwind.config.js:25` | **Tenere** | — |
| `fastexcel`, `tzdata`, `psycopg`, `python-multipart` | Zero import diretti, ma usati indirettamente (Polars `read_excel`, `zoneinfo`, driver SQLAlchemy, upload FastAPI) | **Tenere** | Toglierli rompe import xlsx, fuso orario, DB, upload |
| `pytest`, `pytest-httpx` in `backend/requirements.txt` | Il `Dockerfile:4` installa tutto `requirements.txt` → gli strumenti di test finiscono nell'immagine di produzione | **Spostare** in `requirements-dev.txt` e installarli solo in CI | Basso: va aggiornato `.github/workflows/ci.yml` |
| `passlib` + `bcrypt==4.2.0` | A ogni avvio il log mostra `(trapped) error reading bcrypt version … AttributeError` (visto nei log backend). passlib non è più mantenuto | **Rivedere**: passare a `bcrypt` diretto (hash compatibili) | Medio: tocca il login, servono i test di `test_auth*` |
| `frontend/vite.config.dev8001.mjs`, `dev8002.mjs` | Esistono solo in locale, gitignorati (`git ls-files` mostra solo `vite.config.ts`) | **Tenere** (non sono nel repo) | — |
| Endpoint backend | Nessun orfano (vedi sopra) | **Tenere** | — |
| `top_authors` (legacy) in `sql_summary.py:213/777` | Non mostrato in UI, ma usato come contesto AI da `ai/digest.py:56` e `ai/ask.py:31` | **Tenere** | Toglierlo impoverisce insight e "Chiedi ai dati" |

**Totale codice morto certo:** 7 file, 374 righe, 3 dipendenze npm.

---

## 2. Prodotto

| Funzione | Problema | Proposta | Motivo | Costo se sbagliata |
|---|---|---|---|---|
| **Tre riassunti AI**: Riepilogo esecutivo (Dashboard, `analytics.py:645`), Insight (Report, `output.py:55`), Chiedi ai dati (`ask.py:96`) | I primi due fanno quasi la stessa cosa: un LLM che sintetizza gli stessi aggregati, in due sezioni diverse. Doppio costo LLM, l'utente non sa quale usare | **Unire** Riepilogo esecutivo e Insight in un solo "Riepilogo AI" (in Dashboard, esportabile dal Report). **Tenere** Chiedi ai dati (domanda libera, valore diverso) | Un solo punto di verità per la sintesi, meno chiamate LLM | Basso: se servono due livelli (breve vs esteso), si reintroduce come opzione "lungo/corto" |
| **Top autori** (`TopAuthorsTable`) e **Influencer** (`TopInfluencers`), entrambi in `AudienceDetails.tsx:53-54` | Due classifiche di autori una sotto l'altra: una per sentiment negativo (stile Brandwatch), l'altra per impatto | **Unire** in una tabella con ordinamento selezionabile (Impatto / Più critici) | Stessa domanda ("chi conta?"), meno scroll | Medio: chi usa la vista "più critici" deve trovare il selettore |
| **Indice di Visibilità** | Il 40% del peso è sulla **reach** (`indices.py:8`), che nei dataset reali è **0%** valorizzata (CLAUDE.md, "NB DATO"). L'indice parte quindi con 40 punti su 100 "morti", e non è chiaro all'utente | **Rivedere**: se la reach copre < 15%, ridistribuire il suo peso su volume/audience/amplificazione e mostrarlo nella card | Un indice più onesto e comparabile tra dataset | Medio: cambia i valori storici; va annunciato |
| **Filtro brand** su Temi e Chiedi ai dati | La chip resta attiva in tutti i tab, ma `api/themes.py` e `api/ask.py` non leggono `brand` (grep vuoto). L'utente crede di vedere i temi del brand e vede quelli di tutto il progetto | **Rivedere**: applicare il brand anche lì, oppure **nascondere** la chip su quei tab con la scritta "vale solo per Dashboard e Report" | Trappola nota da CLAUDE.md, rischio di conclusioni sbagliate in un report | Alto se non si fa nulla: errore di analisi davanti al cliente |
| **Geo / Genere / Età** | Copertura spesso bassa: Geo 14% su proj 44, età 3,5% sui progetti news | **Tenere** il gate al 15% già presente; **togliere** la sezione dal PPTX quando è nascosta (già così) | Il gate funziona; nessun lavoro | — |
| **Reach nel tempo** | Rimossa a favore di "Interazioni nel tempo" perché la reach è 0% | **Tenere** la scelta | — | — |
| **Sezione Dati affollata**: Upload, Fonti automatiche, Brandwatch, Dataset, Sentiment AI, Età (regole), Età (AI), tabella contenuti | Otto blocchi in colonna. Le due card età e quella del sentiment sono "arricchimenti" separati con bottoni simili | **Unire** Sentiment AI + Età + Affina età in un solo pannello "Arricchisci i dati" con 3 azioni | Meno rumore, logica unica (job in background + avanzamento) | Basso |
| **Stima età con AI (Fase 2)** | Costa chiamate LLM, è una stima (dato etico-sensibile), utile solo sui social con molti autori | **Nascondere** dietro un'opzione in Impostazioni (spenta di default) | Funzione di nicchia, rischio reputazionale se letta come dato certo | Basso: chi la usa la riattiva |
| **Word cloud** | Il pannello più costoso (~150 s nel precalcolo su 77k), valore analitico basso rispetto a Temi ed Entità | **Nascondere** (già lazy); valutare di **togliere** dal precalcolo del warmer | Riduce di ~2,5 minuti il warm su dataset grandi | Basso: resta su richiesta |
| **Grafo dei temi + sottotemi** | Lento la prima volta (~15 s), molto apprezzato a vista ma raramente usato nei report | **Tenere** (già lazy e in cache) | Buon rapporto valore/costo dopo le ottimizzazioni | — |
| **Fonti automatiche (RSS/GDELT)** in progetti listening | Pannello sempre visibile in Dati, ma la strategia "Fonti" non è mai stata decisa (CLAUDE.md, "PROSSIMO") e GDELT dà solo i titoli | **Nascondere** per i progetti listening finché la decisione non è presa | Evita aspettative su una funzione incompleta | Basso |
| **Due progetti "Brandwatch"** (id 91 e 92) | Duplicati creati da clic ripetuti | **Togliere** uno dei due (lo decide l'utente); valutare un nome unico per organizzazione | Igiene dati | Nessuno se si sceglie quello vuoto |

---

## 3. Le 5 proposte più utili

1. **Filtro brand onesto su Temi e Chiedi ai dati.** Applicarlo davvero, oppure nascondere la chip lì. È l'unico punto che può produrre **conclusioni sbagliate** in un report.
2. **Indice di Visibilità senza la reach vuota.** Ridistribuire il 40% di peso quando la reach copre meno del 15%, e dirlo nella card.
3. **Un solo "Riepilogo AI"**, che unisce Riepilogo esecutivo e Insight: metà delle chiamate LLM e niente doppioni.
4. **Pulizia del codice morto:** 7 file (374 righe) e 3 dipendenze Radix mai usate. Lavoro di 10 minuti, senza rischi.
5. **Sezione Dati più semplice:** un pannello "Arricchisci i dati" (sentiment + età), con l'età via AI dietro un'opzione e le Fonti automatiche nascoste nei progetti listening.

**Fuori da questo audit:** test funzionale nel browser e audit UX (affidati a un altro agente). I file `ProjectSwitcher.tsx` e `dialog.tsx` erano in modifica nella stessa sessione (fix del focus) e non sono stati valutati qui.

---

## Stato al 2026-10-24

| Proposta | Stato | Come |
|---|---|---|
| 1. Filtro brand su Temi e Chiedi ai dati | ✅ fatto | Applicato davvero (stesso meccanismo della Dashboard, brand nella chiave cache, 422 prima dell'LLM); la generazione della tassonomia resta su tutto il progetto |
| 2. Indice di Visibilità senza la reach vuota | ✅ fatto | Sotto il 15% di copertura il peso va su volume/audience/amplificazione; `visibility.adjustment` in API e riga esplicativa nella card. Test01: 24,6 → 41,0. **Nota:** la premessa "reach quasi sempre vuota" valeva solo per gli export; il connettore API Brandwatch la perdeva (corretto il 2026-10-24) |
| 3. Un solo "Riepilogo AI" | ✅ fatto (opzione A) | Executive summary rimosso (endpoint, generatore, cache); la card Dashboard mostra l'insight salvato del Report, già usato dal PPTX |
| 4. Codice morto | ✅ fatto | 7 file (374 righe) e 3 dipendenze Radix rimossi |
| 5. Sezione Dati più semplice | ✅ fatto, con una variante | Pannello unico "Arricchisci i dati"; affinamento AI sotto "Opzioni avanzate". Le Fonti automatiche NON sono nascoste nei progetti listening (servono anche lì, es. RSS): sono richiudibili, chiuse all'apertura |
| Top autori + Influencer in una tabella | ⏳ aperto | — |
| `pytest` nell'immagine di produzione, `passlib` | ✅ fatto | `requirements-dev.txt` per i test; `passlib` rimosso, bcrypt diretto con gli hash esistenti validi |
| Word cloud fuori dal warmer | ⏳ aperto | — |
| Due progetti "Brandwatch" (91, 92) | ✅ fatto | Tenuto il 91, cancellato il 92 |
