# AI opzionale e a basso costo — progetto

Data: 2026-10-25 · Stato: proposta (nessun codice scritto) · Autore: sessione Claude, da approvare

## 1. Perché

Regola del proprietario, vincolante: **Research.Insight deve funzionare senza AI.** L'AI si usa
solo quando l'utente la chiede in modo esplicito. Il prodotto andrà a clienti esterni: alcuni non
vorranno usarla, altri la pagheranno cara. Ogni chiamata a un modello linguistico (LLM, il servizio
a pagamento che "scrive" testo) è un costo variabile e un punto di rottura se l'org non ha chiavi.

Obiettivo di questo documento: (1) inventario verificato nel codice di ogni punto che può chiamare
un LLM; (2) per ogni funzione la scala delle alternative, dalla più economica; (3) un disegno
trasversale (interruttore AI per org, stima di costo prima dell'azione, registro dei consumi,
tetto mensile); (4) fasi, test, rischi, decisioni del proprietario.

## 2. Inventario verificato nel codice

Tutte le chiamate passano da un solo imbuto: `backend/app/ingest/ai/llm.py:complete()` (LiteLLM).
Il modello di default si risolve con `app/ai/models.py:resolve_default_model`, che solleva
`NoProviderConfiguredError` → handler globale in `main.py` → **409** con messaggio italiano.
Chiamanti trovati con `grep -rl "complete(" backend/app` + iniezioni via `complete_fn`:

| # | Funzione | Codice | Innesco | Dimensione della chiamata (dal codice) | Alternativa deterministica già presente | Org senza chiave oggi |
|---|---|---|---|---|---|---|
| 1 | **Mapping colonne all'import** | `ingest/mapping.py:propose_mapping` → `ingest/ai/mapping_suggest.py` | **AUTOMATICO** alla preview, se nessun template, manca ≥1 campo chiave (`_needs_ai_mapping`) e ci sono colonne irrisolte | 1 chiamata per file; ≤40 colonne (`_AI_MAX_COLUMNS`), 3 righe campione | Sì: template → alias+fuzzy (`_heuristic_match`) | Fallback **silenzioso**: l'eccezione è inghiottita (`except Exception: ai_map = {}`) |
| 2 | **Classificazione RepTech** (sentiment, interlocuzione, tono) | `reptech/pipeline.py:run_pipeline` → `reptech/classifier.py` (batch 20) | **AUTOMATICO**: `after_ingest` (confirm import, ogni run delle fonti automatiche/scheduler) e a ogni dizionario valido (`api/reptech.py`) | 1 chiamata ogni 20 post di utenti; tutti i post nuovi del progetto | Sì: `reptech/core/lexicon.py` (`lexicon@v1`), tono a regole `core/tone.py`, topic a regole | Ripiego lessicale **dichiarato** nello stato del job (warning) |
| 3 | Monitoraggio RepTech (playground, batch Excel ≤1.000 righe, valutazione, bias, «Esegui modello») | `api/reptech_monitor.py` → `registry.classifier_for` | Bottone (solo Supervisor) | Batch: fino a 1.000 testi / 20 = 50 chiamate; bias = n. enti sostituti × testi × 2 modalità | Sì, se il modello scelto è `lexicon` | Usa il modello scelto; con LLM senza chiave → errore |
| 4 | Sintesi AI (insight) — Report, card «Sintesi per il management», PPTX | `api/output.py` + `ai/insight.py`, digest `ai/digest.py` | Bottone «Genera»; il GET legge l'ultimo salvato (nessuna chiamata al caricamento, verificato in `ExecutiveSummary.tsx`/`InsightPanel.tsx`) | 1 chiamata; digest aggregato + ≤20 testi campione (`select_text_sample cap=20`) | Parziale: `frontend/src/lib/lens/insights.ts` (insight automatici, porting VeraLab) | 409 |
| 5 | Chiedi ai dati | `api/ask.py` + `ai/ask.py` | Bottone (sezione oggi fuori dal menu) | **2 chiamate** per domanda: `extract_filter` + `answer` (contesto: top 10 autori, top 5 post) | Parziale: confronto brand deterministico (`/analytics/brand-comparison`) | 409 |
| 6 | Generazione temi (tassonomia) | `api/themes.py:generate` + `ai/themes.py` | Bottone «Aggiorna temi» (con conferma di costo, ondata UX) | 1 chiamata; campione `sample_for_taxonomy cap=400` testi × 280 caratteri | Assegnazione già deterministica (`assign_themes`, store `mention_theme`); **manca** una tassonomia senza AI e un editor manuale | 409 → Temi resta vuoto (`needs_generation`) |
| 7 | Sentiment mancante (listening) | `api/sentiment.py` + `ai/sentiment.py` | Bottone in Dati | 1 chiamata ogni 20 testi (`_BATCH=20`, testo ≤300 car.) su **tutte** le righe senza sentiment | **No** per i progetti listening (il lessico RepTech esiste ma non è usato qui) | 409 pre-flight |
| 8 | Affinamento età (Fase 2) | `api/age_llm.py` + `ai/age_estimator.py` | Bottone in «Opzioni avanzate» | top-N autori (default 200, max 2.000), batch 10, profilo ≤600 car. → 20 chiamate di default | Sì: Fase 1 euristica `metrics/age.py` | 409 pre-flight |
| 9 | «Cosa si dice» nei picchi | `analytics.py:peak-summary` + `ai/peak_summary.py` | Bottone per card | 1 chiamata; ≤60 testi × 400 car., dedup | Sì: box «Picco» deterministico (`peak_detail`, post rappresentativo, tema) | 409; settimana vuota → statico senza LLM |
| 10 | Suggerimento brand | `api/brands.py` + `ai/brand_suggest.py` | Bottone con conferma (admin) | 1 chiamata; 300 testi × 300 car. | Parziale: `entity_breakdown` (#hashtag/@menzioni) | 409 |
| 11 | Test chiave | `api/settings.py:test_llm_key` | Bottone | 1 chiamata «ping» | — | n/a |

**Cosa parte da solo (da correggere):**
- **#2 RepTech**: a ogni import/fonte automatica/dizionario, se l'org ha una chiave, classifica con
  LLM tutti i post nuovi senza chiedere. Con lo scheduler fonti acceso diventa un costo ricorrente.
- **#1 Mapping**: alla preview, piccolo ma non chiesto.
- **Chiavi d'istanza**: `security/keys.py:configured_providers` considera configurato un provider
  anche se la chiave è solo nell'env del server. In multi-tenant **ogni org senza chiavi proprie
  spende sulla chiave dell'operatore**, e l'interruttore «AI spenta» non basterebbe a impedirlo.
  Va deciso (vedi §7).

Nessun LLM nel warmer (`metrics/warmer.py`), nei pannelli Dashboard/lens, negli export, nel worker
BERTopic (`reptech/worker.py`, locale).

## 3. Scala delle opzioni

Legenda: **A** nessuna AI (regole/SQL/statistica) · **B** modello piccolo locale · **C** AI
economica (modello cheap, campioni piccoli, batch, cache per hash del testo, una chiamata salvata
per sempre) · **D** «maestro-studente» (l'LLM etichetta 300-500 esempi, un classificatore locale
TF-IDF+regressione logistica etichetta il resto) · **E** modello top su richiesta esplicita.

**Vincoli onesti per B.** L'immagine `backend/Dockerfile.ml` (torch CPU, sentence-transformers) esiste
solo per il worker BERTopic sotto `profiles: ["ml"]`. Sul Mac di sviluppo (8 GB, VM Docker 3,6 GB,
backend già ~2 GB) un modello transformer in RAM accanto al backend ha già causato OOM in passato.
B è realistico solo in un container separato, a richiesta, su un server del cliente con ≥8 GB
dedicati; non nel processo web. D invece usa scikit-learn (TF-IDF + logistica: pochi MB, CPU,
secondi su 77k righe) ed è compatibile con i vincoli attuali.

**Stima dei token.** Assunzione dichiarata: ~4 caratteri per token in italiano, più prompt e
risposta. I prezzi NON sono nel codice: la stima in euro va calcolata da una tabella prezzi
configurabile (§4.2), non scritta qui.

| Funzione | A (no AI) | B | C | D | E | Raccomandazione |
|---|---|---|---|---|---|---|
| Mapping import | Già c'è: template + alias/fuzzy + wizard manuale | — | 1 chiamata, già piccola | — | — | **A di default**; AI solo come bottone «Suggerisci con AI» nella card del file |
| Sentiment listening | Lessico: riusare `reptech/core/lexicon.py` (+ negazioni, emoji) come per RepTech, marcato `lexicon@v1` | Modello multilingue tipo XLM-R sentiment: ~1 GB RAM, solo container ml | Batch 20 già presente; aggiungere **cache per `text_sig`** (md5 del testo normalizzato, già esistente): i duplicati/repost non si ripagano | **Sì**: 400 testi etichettati dall'LLM (20 chiamate) → TF-IDF+logistica sul resto; riusa `ml/reptech_ml/labeling/distill.py` | Top model sui 400 esempi del maestro | **A di default, D come «Migliora con AI»** (costo fisso ~20 chiamate invece di N/20: su 77k righe 3.850 → 20) |
| Classificazione RepTech | Già c'è: lessico + tono a regole | Idem | Cache per `text_sig` | D è la strada già usata nell'RDI (`ml/reptech_ml/labeling`) | Modello scelto da Monitoraggio | **Spegnere l'automatico**: pipeline sempre con lessico; LLM solo da «Esegui modello» in Monitoraggio, con stima |
| Temi | **Nuovo**: tassonomia senza AI = keyword per cluster con c-TF-IDF/TF-IDF sul campione (riusare `word_cloud`/stopword di `insights.py`, `prune_generic_keywords`), oppure i topic BERTopic del worker se attivo; **+ editor manuale** dei temi (nome + keyword) | BERTopic con MiniLM (già nel worker ml) | Campione 400→150 testi, modello cheap; il risultato è già salvato in `ProjectThemes` (una chiamata, poi deterministico) | — | Top model per nominare bene i temi | **A (keyword + editor) come percorso base; C/E come «Proponi temi con AI»** |
| Sintesi AI (insight) | Insight automatici `lib/lens/insights.ts` portati anche nel Report/PPTX (testo a modello da regole: picchi, quote, delta) | — | Già 1 chiamata salvata; modello cheap di default, digest già compatto | — | Su richiesta | **A sempre visibile; AI come extra salvato** |
| Chiedi ai dati | Domande guidate: menu di domande frequenti mappate su endpoint esistenti (volume, top canali, confronto brand, picchi) | — | Unificare le 2 chiamate in 1; cache per (domanda normalizzata, filtri, data_ver) | — | Su richiesta | **Fuori dal menu già oggi: lasciarla solo con AI accesa** |
| Cosa si dice (picchi) | Già c'è il box «Picco» deterministico; aggiungere top keyword della settimana vs resto (log-odds o TF-IDF) | — | 60→30 testi; cache per (progetto, settimana, polarità, data_ver) | — | — | **A visibile, C su bottone** |
| Età Fase 2 | Fase 1 euristica già presente | — | top-N 200→50 di default, batch 10 | — | — | **A; C su bottone** (già così) |
| Suggerimento brand | `entity_breakdown` + nomi propri frequenti (parole maiuscole ricorrenti) come proposte, verificate con `brand_store.match_counts` | — | 300→150 testi | — | — | **A come proposte gratuite, C su bottone** |
| Test chiave | — | — | 1 ping | — | — | Resta; non conta nel tetto |

## 4. Disegno trasversale

### 4.1 Interruttore «AI accesa / spenta» per organizzazione
- **Dove**: nuova tabella `org_ai_settings` (PK `org_id`, FK `organizations`): `ai_enabled bool`
  (default da decidere, §7), `monthly_cap_eur numeric NULL`, `allow_instance_keys bool`,
  `updated_at`. Tabella a parte invece di colonne su `organizations`: si estende senza toccare auth.
- **Unico punto di controllo**: in `complete()` (l'imbuto) e in `resolve_default_model`, prima di
  tutto: se `db`+`org_id` e `ai_enabled=False` → `AiDisabledError`. Handler globale in `main.py` →
  **409** «L'AI è spenta per la tua organizzazione. Un amministratore può accenderla in
  Impostazioni.» (distinto dal 409 «nessuna chiave»: campo `code: "ai_disabled"` vs
  `"no_provider"`). I punti che oggi fanno `except NoProviderConfiguredError: raise` vanno estesi a
  una base comune `AiUnavailableError` per non finire nel `except Exception → 502`.
- Chiamate senza `org_id` (es. job senza contesto) con AI: vietate quando il flag esiste
  → ogni chiamante deve passare `org_id` (oggi quasi tutti lo fanno; verificare `reptech_jobs`).
- **UI**: `GET /ai/status` → `{enabled, has_provider, cap, spent_month}`; hook `useAiStatus()` nel
  frontend; un componente `<AiAction>` avvolge tutti i bottoni AI: con AI spenta il bottone non
  compare (al suo posto una riga muted «Disponibile con l'AI accesa» solo per admin), con AI accesa
  mostra la stima prima del clic. Il selettore modelli (`/ai/models`) torna vuoto con AI spenta.
- Permessi: solo owner/admin cambiano il flag (`require_role("admin")`), evento nel registro di
  sicurezza `ai.settings` (pattern `app/security/audit.py`, record dopo il commit).

### 4.2 Stima di costo prima di ogni azione
- Endpoint `GET /projects/{id}/ai/estimate?feature=…&model=…&<parametri>`: calcola **senza
  chiamare l'LLM** n. chiamate e token in ingresso dai dati reali, con le stesse funzioni di
  campionamento usate dall'azione (es. `sample_for_taxonomy`, conteggio righe target del sentiment,
  `top_n` età), così stima e azione non divergono. Token = caratteri/4 + prompt fisso misurato una
  volta per feature + risposta massima prevista.
- Prezzo: tabella `PRICE_PER_MTOK` in `ai/models.py` accanto a `CURATED_MODELS` (in/out per
  modello), **compilata dal proprietario** e marcata con data; modello sconosciuto → stima solo in
  token, «costo non stimabile».
- Il frontend mostra «≈ N chiamate · ≈ X token · ≈ € Y (stima)» nel dialog di conferma già usato da
  «Aggiorna temi» e «Suggerisci brand».

### 4.3 Registro dei consumi + tetto mensile
- Tabella `ai_usage` (id, `org_id`, `project_id` NULL, `user_id` NULL, `feature`, `model`,
  `tokens_in`, `tokens_out`, `est_cost_eur` NULL, `status` ok/error, `created_at`), indice
  (`org_id`, `created_at`). Scritta da `complete()` leggendo `response.usage` di LiteLLM (token
  reali; se assenti, stima). `complete()` riceve un nuovo kwarg `feature: str` obbligatorio per i
  chiamanti con org. Da aggiungere a `delete_project_cascade` (project_id SET NULL o delete: §7).
- **Tetto morbido**: prima di ogni azione, se `spent_month + stima > monthly_cap_eur` → 409
  `code: "cap_reached"` con il residuo; l'admin può alzarlo. Per i job lunghi (sentiment, RepTech)
  il controllo si ripete per batch: il job si ferma pulito con stato «interrotto: tetto raggiunto».
- Pagina «Consumi AI» in Impostazioni: totale mese per funzione e modello, ultime chiamate.

### 4.4 Mapping AI da automatico a bottone
- `propose_mapping` non riceve più il suggester alla preview (`suggester=None`); i file restano
  con la mappatura euristica e lo stato «review» quando mancano campi chiave (già gestito dal
  wizard con `reviewHintText`).
- Nuovo `POST /projects/{id}/ingest/{upload_id}/files/{n}/ai-mapping` che chiama lo stesso
  `LiteLLMMappingSuggester` sulle colonne irrisolte e restituisce le proposte (`source="ai"`).
- `FileMappingCard`: bottone «Suggerisci con AI» solo se AI accesa e il file è in «review».

### 4.5 RepTech senza chiamate automatiche
- `run_pipeline` usa sempre `LexiconReptechClassifier` salvo che il modello attivo del registro sia
  LLM **e** il progetto abbia `auto_llm=true` (default false, scelta esplicita del Supervisor in
  Monitoraggio, con stima per import). Altrimenti l'LLM si usa solo da «Esegui modello».
- Il registro modelli e l'attivazione restano invariati.

### 4.6 Stati vuoti onesti con AI spenta
- **Temi senza tassonomia**: invece di «Genera temi» → «Crea temi dalle parole chiave» (gratuito,
  §3) + «Crea tema a mano». Editor: `PUT /projects/{id}/themes` (lista `{id,name,keywords[]}`,
  validazione come `tracked_brands`), salva una nuova riga `ProjectThemes` (`source="manual"`) →
  invalida cache e `mention_theme` da sola via `tax_ref`. La stessa UI permette di correggere una
  tassonomia nata dall'AI.
- **Sentiment mancante**: «Calcola sentiment (regole, gratuito)»; con AI accesa anche «Migliora con
  AI (≈ €…)». Ogni riga ha già spazio per la provenienza (pattern `age_source`): aggiungere
  `sentiment_source` (`file`/`lexicon`/`distilled`/`llm`) per dirlo nell'interfaccia.
- **Report/PPTX**: sezione insight sempre presente con gli insight automatici; quella AI solo se
  generata.

## 5. Fasi (valore/rischio)

| Fase | Contenuto | Perché ora | Rischio |
|---|---|---|---|
| **F1 — fetta minima, rilasciabile da sola** | `org_ai_settings.ai_enabled` + controllo in `complete()` + `AiUnavailableError`→409 + `GET /ai/status` + `<AiAction>` che nasconde i bottoni + **mapping a bottone** + **RepTech non automatico** + flag `allow_instance_keys` | Chiude tutte le chiamate non chieste e garantisce «zero chiamate» a chi spegne | Basso: nessuna migrazione dati, solo una tabella nuova |
| F2 | Stima prima dell'azione + `ai_usage` + tetto mensile + pagina consumi | Il cliente vede e limita la spesa | Medio: kwarg `feature` su tutti i chiamanti |
| F3 | Temi senza AI (keyword) + editor manuale | Temi è l'unica sezione che resta vuota senza AI | Medio: tocca la tassonomia (parità `assign_themes` da mantenere) |
| F4 | Sentiment listening a regole + `sentiment_source` | Sentiment base gratuito | Medio: qualità del lessico su dati social, va misurata |
| F5 | Distillazione D per sentiment (poi RepTech) | Qualità vicina all'LLM a costo fisso | Medio-alto: serve validazione su golden set |
| F6 | Cache per `text_sig` sulle risposte LLM per testo + riduzione campioni (temi 150, picchi 30, brand 150, età 50) | Costo C più basso | Basso, ma ogni riduzione va confrontata sulla qualità |

## 6. Test richiesti

- **Parità «AI spenta»**: fixture che fa `monkeypatch` di `app.ingest.ai.llm.complete` (e di
  `litellm.completion`) con una funzione che **solleva** `AssertionError("LLM chiamato")`; con
  `ai_enabled=False` si percorrono: import preview+confirm (listening e RepTech), dashboard
  (overview/summary/indices/lens rows/posts), temi (GET, keyword, editor), Dati, export
  CSV/XLSX/PPTX, report RepTech, fonti automatiche `run_source`, warmer. Nessuna eccezione = pass.
- Con AI spenta ogni endpoint AI risponde 409 `code="ai_disabled"` **prima** di DB pesanti e LLM
  (insight, ask, themes generate, sentiment, age refine, peak-summary, brands suggest, monitor run/
  playground con modello LLM, ai-mapping).
- Con AI accesa e senza chiave: 409 `code="no_provider"` invariato (test esistenti
  `test_default_model.py` restano verdi).
- `allow_instance_keys=False`: org senza ProviderKey con env impostata → `configured_providers`
  vuoto → 409.
- Mapping: la preview non chiama mai il suggester (spy con contatore = 0); il bottone sì.
- RepTech: confirm con chiave presente e `auto_llm=false` → classificatore `lexicon@v1`, contatore
  chiamate 0.
- Stima: per ogni feature, n. chiamate stimate == n. chiamate effettive con `FakeGenerator`
  conteggiato (stessa funzione di campionamento).
- Registro: una riga `ai_usage` per chiamata, token dal `usage` finto; tetto superato → 409 prima
  della chiamata; job interrotto al batch successivo.
- Temi manuali: `assign_themes` con tassonomia manuale == store `mention_theme` (parità esistente).
- Tutto anche su Postgres (regola del progetto: smoke PG obbligatorio).
- Frontend (vitest, funzioni pure): visibilità di `<AiAction>` per (enabled, has_provider, ruolo),
  formattazione della stima.

## 7. Decisioni del proprietario

1. **Default per le org nuove**: **DECISO (utente, 2026-10-25): tutte le organizzazioni partono con l'AI spenta, Internal compresa.**
   Si attiva dal menu (Collegamenti → «Chiavi dei modelli AI»), da admin/owner. La migrazione imposta Internal a «spenta».
2. **Chiavi d'istanza** (`.env` del server): **DECISO (utente, 2026-10-25): l'AI si attiva «con le proprie chiavi».**
   Ogni organizzazione usa SOLO le chiavi salvate da lei (`ProviderKey`); le chiavi del server non servono mai a un'org
   (niente ripiego su `.env` nelle richieste delle org). Il flag `allow_instance_keys` non serve più. Per attivare l'AI
   serve almeno una chiave dell'org.
3. **Prezzi**: chi compila e aggiorna `PRICE_PER_MTOK` e in che valuta; accettare stime in soli token
   per i modelli senza prezzo.
4. **Tetto mensile**: valore di default (nessuno / X €) e se a tetto raggiunto bloccare o solo avvisare.
5. **RepTech `auto_llm`**: per la gara serve classificazione LLM automatica sugli import? Se sì,
   resta come opzione esplicita del Supervisor con stima per import.
6. **Distillazione**: accettare un modello locale «meno accurato ma gratuito» come sentiment di
   default nei progetti listening, dichiarato in UI.
7. **`ai_usage` alla cancellazione di un progetto**: tenere le righe (contabilità) con
   `project_id` NULL oppure cancellarle.
8. Se il billing M5.3 dovrà rifatturare il consumo AI: allora `ai_usage` diventa dato contabile
   (precisione, conservazione).

## 8. Rischi

- **Divergenza stima/costo reale**: mitigata usando le stesse funzioni di campionamento e i token
  reali di `response.usage` nel registro.
- **Chiamanti che sfuggono al controllo**: un nuovo modulo che usa LiteLLM direttamente salterebbe
  `complete()`. Mitigazione: test che `grep` il codice e fallisce se `litellm` è importato fuori da
  `ingest/ai/llm.py` (e dal pacchetto `ml/` offline).
- **Qualità del percorso senza AI** (lessico, temi a keyword) più bassa: va dichiarata nella UI con la
  provenienza, non nascosta.
- **Job lunghi e tetto**: interrompere a metà lascia righe parzialmente arricchite; è già il
  comportamento dei batch falliti (ritentabili), va solo esposto.
- **Regressioni RepTech**: cambiare il default della pipeline cambia i numeri delle demo; rifare lo
  smoke `demo_seed` e confrontare.
- RAM: l'opzione B nel processo web è esclusa per i limiti della macchina (OOM già visti).

## 9. Fuori perimetro

- Billing e fatturazione (M5.3); qui solo il registro e il tetto.
- Implementare B (modelli transformer locali) oltre al worker BERTopic già esistente.
- Cambiare la semantica di `assign_themes` o del match brand.
- Ottimizzazioni dei prompt o cambio dei modelli curati.
- Cifratura/rotazione delle chiavi (già in M5.1).
- Il pacchetto offline `ml/reptech_ml` (RDI): resta com'è, fuori dall'immagine di produzione.
