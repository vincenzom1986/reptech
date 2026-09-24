# RepTech — Motore AI per la RDI (gara Banca d'Italia G001/26) — design

Data: 2026-09-24 · Branch: `claude/relaxed-mendel-1myn3z` · Base: research-insight

## Contesto

Gara Banca d'Italia 24I11 – G001/26 ("soluzione SaaS per indicatori di reputazione di tutela
degli intermediari", sistema **RepTech**). Documenti: Capitolato tecnico (All. 1), Istruzioni
redazione offerte e valutazione (All. B.2 V2, tabelle rettificate da Chiarimenti n.1),
Modello offerta tecnica (All. B.1), Chiarimenti e rettifiche n.1 e n.2.

Decisione presa a monte (analisi di copertura): **research-insight è la base della piattaforma**
(backend FastAPI/Postgres, auth multi-tenant, layer LLM, export, CI); Intelligence
(client-side, niente backend) non è riusabile come piattaforma — se ne portano solo idee
algoritmiche (noise filter, termini distintivi TF-IDF, calibrazione sentiment contestuale).

Questa spec copre **solo il motore AI misurato nella RDI**, perché è:
- **eliminatorio**: RF-IA-MON-OBB-005 richiede somma punti ≥ 6 su QUAN-001/002/003, pena esclusione;
- **il pezzo che vale di più**: 30 dei 50 punti del "pregio tecnico" (10+10+10);
- **richiesto "alla presentazione dell'offerta"** (non al collaudo).

### Cosa misura la RDI (All. B.2 §2.2 e §4, tabelle rettificate)

Prova live 30–60 min: download dataset → elaborazione → upload output. Formati I/O e
algoritmi di calcolo metriche comunicati in una seduta pubblica preventiva.

| Requisito | Misure | Punti (0–10 ciascuna, requisito = media) |
|---|---|---|
| RF-IA-MON-QUAN-001 Sentiment sui post | Precision e Recall su {negativo ∪ fortemente negativo}; Macro-F1 (5 classi) | P: 50%→1 … ≥95%→10 (passo 5%); R: 60%→1 … ≥96%→10 (passo 4%); F1: come P |
| RF-IA-MON-QUAN-002 Topic modelling non supervisionato | Topic Coherence; Topic Diversity | ≥50%→1 … ≥95%→10 (passo 5%) |
| RF-IA-MON-QUAN-003 Topic analysis rule-based/semi-supervisionata | Misclassification Rate; Unclassified Rate | MR: ≤20%→1 … <2%→10 (passo 2%); UR: ≤30%→1 … <3%→10 (passo 3%) |

Vincolo All. A.5: dichiarare titolo legittimo sul modello IA e che quello usato in RDI è **il
medesimo** (o "sostanzialmente invariato") rispetto all'offerta.

## Vincoli decisi nel brainstorming

1. **Deploy su Aruba** (DC italiani → RNF-SEC-OBB-007 ok). **Modelli self-hosted come default**,
   con **switch per-task a LLM esterni** (via LiteLLM già presente).
2. **Compute**: inferenza **solo CPU** in produzione; **training su GPU a noleggio in UE**.
3. **Dati**: export Sprinklr/Brandwatch (one-shot o periodici) + scraper (Apify, Serper) +
   eventuali account social della Banca. Nessun dato etichettato esistente → **distillazione LLM**.
4. **Validazione umana**: golden set interno di **1.500 testi**, doppia annotazione.
5. **Approccio A**: modelli specializzati per task + harness unico.
6. Codice di training/valutazione in **`ml/` nello stesso repo**, dipendenze separate.

## Non-obiettivi (brainstorming separati)

- Ricostruzione thread/interlocuzioni, tempi di risposta, reiterazioni, indicatori SOCIAL-012…015.
- Connettori delle fonti in produzione e licensing (≥3/6 fonti social, ≥100/121 testate).
- Modello di dominio RepTech (enti vigilati, Dizionario Enti, vista annuale, ottili).
- SAML 2.0, MFT (HTTPS X.509 / SFTP), ruoli User/Supervisor da file, dashboard della gara.
- Qualificazione ACN QC1 / certificazioni ISO, DR, processi (temi societari EY).

## 1. Architettura e collocazione

```
research-insight/
├─ backend/app/ml/                    ← inferenza nel SaaS (CPU)
│   ├─ tasks.py        TaskModel Protocol: sentiment | topic_unsup | topic_rules | interlocution
│   ├─ backends/
│   │   ├─ local.py    onnxruntime + tokenizer, modelli int8
│   │   └─ llm.py      LiteLLM (riusa app/ingest/ai/llm.py, chiavi per-org, resolve_default_model)
│   ├─ registry.py     ModelVersion(task, version=data training, artifact_uri, metrics, data_hash, active)
│   ├─ router.py       task → backend+versione da config per-org; override ?model_version=
│   └─ explain.py      evidenze: regole/keyword colpite, token salienti, confidenza
├─ ml/                                ← training e valutazione (offline, GPU UE; NON nell'immagine)
│   ├─ requirements.txt  torch, transformers, bertopic, optimum/onnx, shap, gensim …
│   ├─ data/           corpus da export BW/Sprinklr/Apify (riusa app/ingest per normalizzare)
│   ├─ labeling/       distillazione LLM (prompt versionati) + import annotazioni umane
│   ├─ train/          sentiment_ordinal.py · bertopic_fit.py · topic_semisup.py · interlocution.py
│   ├─ export/         → ONNX int8 + model card → registry
│   └─ eval/           harness RDI (Excel in → Excel out + metriche % + punti B.2 + timing)
└─ golden/  (fuori da git, cifrato)   golden set + linee guida di annotazione
```

- Inferenza dentro il backend esistente: un solo SaaS, stesse guardie (`_require_project`,
  org-scoping, cache).
- **Registry** su Postgres, artefatti su object storage Aruba. Ogni versione: data di training,
  metriche golden, hash dei dati, model card. Copre RF-IA-RETR-OBB-001 (dropdown per data),
  RF-IA-MOD-OBB-002 (retraining), tracciabilità AI Act / ISO 42001.
- **Router**: es. `sentiment: local@2026-11-03`, `interlocution: llm:<provider/model>`. Lo switch
  è configurazione. **Contratto**: il backend `llm` restituisce lo **stesso schema** del
  `local` (5 classi + score) → harness e dashboard invariati.
- L'attuale sentiment LLM di research-insight (−1..1, 3 fasce) diventa il backend `llm` del task
  sentiment, esteso a 5 classi.

## 2. Dati ed etichettatura

**Corpus** (pre-offerta, Dizionario Enti non ancora disponibile):
- Perimetro proxy di ~50–80 banche/finanziarie italiane (handle social + keyword).
- Normalizzazione col motore ingest esistente; esclusioni allineate a RF-SOCIAL-OBB-002 e
  RF-NEWS-OBB-002: spam, duplicati/near-dup (`dup_cluster_key`), sponsorship, rassegne/quotazioni,
  testi < 3 caratteri.
- Target 30–50k testi bilanciati social/interazione digitale vs news, stratificati per fonte,
  **sovracampionamento dei negativi**.

**Dizionario tematico proxy** (15–25 topic dai temi del capitolato: prodotti critici,
truffe/phishing, furto dati, cessione sportelli, eventi aziendali, mutui, conti, carte/pagamenti,
assistenza, estinzioni, commissioni, cripto, fintech, assicurativo) nello **stesso formato JSON**
atteso per quello ufficiale. Requisito di progetto: **l'addestramento semi-supervisionato è
dizionario-agnostico** — dizionario nuovo = re-training in ore, zero codice (vale anche per RDI e
per il ciclo di aggiornamento mensile, Chiarimenti n.2 R7).

**Distillazione**:
- 2 LLM forti etichettano indipendentemente (prompt versionati): sentiment 5 classi +
  motivazione; topic multi-label dal dizionario o "nessuno"; interlocuzione sì/no + esplicita/implicita.
- Accordo → peso pieno; disaccordo → peso ridotto o coda di revisione umana.
- **LLM esterni solo in sviluppo, su dati di training, mai su dati della Banca** (da dichiarare
  coerentemente in A.5 e nella documentazione AI Act).

**Golden set interno (1.500)**:
- ~60% post / 40% news, sovracampionamento delle classi estreme.
- Linee guida scritte con definizioni operative per classe (es. "fortemente negativo" = accusa,
  frode, danno concreto; "negativo" = lamentela/insoddisfazione) ed esempi.
- 2 annotatori + accordo misurato (Krippendorff α / κ pesato); dirime l'esperto di vigilanza.
- Split fisso: ~1.000 tuning (soglie/iperparametri), ~500 test mai toccato (simula la RDI).
- Riallineamento dopo la seduta pubblica agli esempi ufficiali, se mostrati.

**Rischi**:
- ToS Brandwatch/Sprinklr sull'uso degli export per addestramento → verifica legale **prima**.
- GDPR: handle autori pseudonimizzati nel corpus di training; RNF-PRIV-OBB-001 (scraping e
  diritto d'autore) → privilegiare fonti API/licenziate.
- Golden interno ≠ golden Banca → margine: target interno ≥ soglia + 3 punti.

## 3. Modelli e taratura

Principio: **si ottimizzano i punti delle tabelle B.2**, non metriche generiche. Le tabelle sono
a gradini → soglie/iperparametri scelti massimizzando i **punti attesi** sul tuning set, con
bootstrap per la varianza.

### 3.1 Sentiment (QUAN-001)
- **Input target-aware**: `[ENTE] ⟨nome⟩ [SEP] testo`; nomi degli intermediari **mascherati**
  in training → sentiment *verso l'ente* (RF-SOCIAL-OBB-010) e bias ridotto per costruzione
  (RF-IA-MON-OBB-003).
- Encoder italiano base (es. `bert-base-italian-xxl` / XLM-R base) con **testa ordinale**
  (CORAL o CE con penalità di distanza); adattatori separati **post** e **news** (RF-NEWS-OBB-004).
  News lunghe: titolo + lead + finestre attorno alla menzione dell'ente, max 512 token.
- Taratura: (i) soglia τ su P(neg ∪ fortemente neg) per il trade-off precision/recall;
  (ii) bias per classe per la macro-F1; (iii) **score = Σ pₖ·vₖ**, v = (−1, −0,5, 0, 0,5, 1),
  vincolato all'intervallo della classe assegnata (giudizio e score mai in contraddizione).
  2 decimali per i post, 1 per le news.

### 3.2 Topic modelling non supervisionato (QUAN-002)
- BERTopic: embedding multilingue (tipo e5-base, ONNX), UMAP + HDBSCAN, c-TF-IDF con
  rappresentazione KeyBERT + **MMR** (alza diversity e coherence).
- Stopword IT + di dominio; **nomi degli enti esclusi dalle topic words**; `reduce_outliers`.
- Ricerca iperparametri (min_cluster_size, n_neighbors, K, diversità MMR) sull'obiettivo
  `punti(coherence) + punti(diversity)`; coherence calcolata in **C_v, NPMI, UMass** finché la
  Banca non chiarisce la formula.
- Output: topic per testo + top-10 parole per topic.

### 3.3 Topic analysis con dizionario (QUAN-003)
- Tre stadi a confidenza crescente: (1) **regole** dal dizionario (lemmi, multi-parola,
  negazioni, priorità); (2) **classificatore semi-supervisionato** su etichette deboli (regole) +
  distillazione; (3) **similarità di embedding** con descrizione/esempi del topic.
- Output: topic primario (per la misclassification), eventuali secondari, o "non classificato"
  sotto soglia θ; θ tarata su `punti(MR) + punti(UR)` (metriche opposte).
- Ogni assegnazione riporta **regola/keyword determinante** (serve anche a RF-WEB-DASH-NEWS-OBB-004).
- **Da chiarire in seduta**: il golden della Banca contiene una classe "altro" (testi che
  *devono* restare non classificati)? Cambia la taratura di θ.

### 3.4 Interlocuzioni (playground, non in RDI)
- Classificatore "l'utente manifesta un problema verso l'ente".
- Esplicita/implicita **deterministica**: tag/handle dell'ente (Dizionario Enti) vs solo nome nel testo.

### 3.5 Spiegabilità (RF-IA-MOD-QUAL-001, 5 punti qualitativi)
- Batch: evidenze a basso costo (regole, parole c-TF-IDF, confidenza).
- Playground single-instance: **SHAP** sull'encoder (token evidenziati) — tecnica citata dal
  sub-criterio 4.
- Model card per versione (dati, metriche, limiti) → trasparenza/tracciabilità.

### 3.6 Prestazioni
Target **10.000 testi ≤ 10 min su 8–16 vCPU** (batching, int8, lunghezza dinamica), misurato
dall'harness a ogni build.

## 4. Harness, playground, RDI

### 4.1 Harness = playground batch = strumento RDI (un solo codice)
- CLI `ml/eval/run.py --task sentiment|topic_unsup|topic_rules --model-version … in.xlsx → out.xlsx`
  + endpoint `POST /ml/playground/batch` (solo Supervisor).
- Contratto RF-IA-MON-OBB-001: 1ª colonna testo, colonne successive opzionali (intermediario,
  topic atteso…); output = **stesso file + colonne** (giudizio, score, topic, confidenza, evidenze).
- Con golden: metriche % **e punti B.2 rettificati**; report per versione salvato nel registry.
- **Bias test** (RF-IA-MON-OBB-003): sostituzione del nome intermediario → Δ giudizio/score.
- **Playground single-instance** in UI (sezione Monitoraggio, Supervisor): testo, tipo analisi,
  account target, **dropdown versione modello** (RF-IA-RETR-OBB-001), output + SHAP.

### 4.2 Runbook RDI
- **Prima**: dopo la seduta pubblica adattare l'harness a formati/algoritmi ufficiali;
  **congelare** la versione del modello (hash nel registry, A.5 coerente).
- **Durante** (2 persone): download → validazione schema → batch sull'ambiente Aruba attivo
  (ambiente di test, RNF-INFRA-OBB-001) → controlli automatici (righe in = out, classi valide,
  decimali) → upload.
- **≥ 3 simulazioni cronometrate** su dataset sconosciuti; **piano B**: harness eseguibile in
  locale sugli stessi artefatti ONNX.

### 4.3 Milestone (settimane dall'avvio)

| Settimane | Contenuto |
|---|---|
| S1–2 | Linee guida annotazione, dizionario proxy, corpus 30–50k, avvio distillazione; verifica legale ToS/scraping |
| S2–4 | Golden 1.500 doppio + harness metriche/punti; **baseline** (sentiment LLM attuale + BERTopic default) → distanza dalla soglia |
| S4–7 | Training encoder sentiment, taratura BERTopic, topic con dizionario a 3 stadi, export ONNX, registry, router local/llm |
| S7–8 | Playground UI, bias test, SHAP, benchmark CPU Aruba, simulazioni RDI |
| Post seduta pubblica | Adattamento a formati/metriche ufficiali, congelamento modello, 3 simulazioni |

### 4.4 Criteri di successo (golden test interno)
- **Obbligatorio**: somma QUAN-001+002+003 **≥ 9** (soglia 6 + 3 di margine).
- **Obiettivo**: ≥ 20/30.
- 10k testi ≤ 10 min su CPU Aruba.
- Bias test: Δ giudizio < 2%.
- Backend `llm` intercambiabile con `local` a schema invariato.

## 5. Domande aperte (da chiudere in seduta pubblica o prima)

1. Formula di Topic Coherence usata dalla Banca (C_v / NPMI / UMass / altra) e unità (le
   tabelle rettificate la esprimono in %).
2. Presenza di una classe "altro/non classificabile" nel golden della topic analysis.
3. Dimensione e composizione dei dataset RDI (post vs articoli, lunghezze, lingue).
4. Formato atteso dell'output del topic modelling (assegnazione per testo? liste di parole?).
5. Macro-F1: "eventualmente pesati per la numerosità della classe" → macro o weighted?
6. Disponibilità GPU/CPU sul contratto Aruba (dimensionamento vCPU per il target 3.6).
7. Esito verifica legale su uso degli export BW/Sprinklr per addestramento.
