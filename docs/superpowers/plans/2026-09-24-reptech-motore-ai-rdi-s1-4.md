# RepTech — Motore AI per la RDI, settimane 1–4 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Arrivare, entro la settimana 4, a sapere **quanti punti RDI faremmo oggi**: dizionari proxy, corpus pulito e pseudonimizzato, etichette distillate, golden set con accordo misurato, harness che calcola metriche **e punti B.2 rettificati**, e un report di baseline.

**Architecture:** nuovo pacchetto Python `ml/reptech_ml/` (offline, fuori dall'immagine di produzione) che **riusa** helper del backend (`app.metrics.dedup.norm_text`, i matcher lookaround di `app.metrics.themes`, `app.ingest.ai.llm.complete`). Il nucleo (label, punti, metriche, IO Excel, harness) è **puro Python + openpyxl** → testabile in CI senza torch. Le dipendenze pesanti (BERTopic, gensim per C_v) stanno in `ml/requirements-train.txt` e i relativi test si auto-skippano se assenti. Nessuna modifica al runtime del backend in questa fase.

**Tech Stack:** Python 3.11+ (CI 3.13), openpyxl, LiteLLM (già nel backend), pytest; opzionali: bertopic, sentence-transformers, gensim.

Spec: `docs/superpowers/specs/2026-09-24-reptech-motore-ai-rdi-design.md`

## Global Constraints

- Branch: `claude/relaxed-mendel-1myn3z` (PR vincenzom1986/research-insight#1). Trailer commit:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Backend intoccato**: nessuna migrazione, nessuna nuova dipendenza in `backend/requirements.txt`, nessun import di `ml/` dal backend (dipendenza a senso unico `ml → backend`).
- Nucleo `ml/` **senza numpy/torch**: solo stdlib + openpyxl (+ litellm via backend). Pesanti solo in `requirements-train.txt`.
- **Nessuna chiamata LLM reale nei test**: i labeler si iniettano (Protocol + Fake), come `FakeSentimentScorer`.
- **Mai dati reali in git**: `ml/data/raw/`, `ml/data/corpus/`, `golden/` in `.gitignore`. In git solo dizionari proxy, prompt, linee guida, codice, fixture sintetiche.
- Test ml: `cd ml && PYTHONPATH=.:../backend python -m pytest -q`. Test backend invariati: `cd backend && pytest -q`.
- Italiano per commenti, copy e documenti; identificatori in inglese come nel resto del repo.

## Attività non-codice (in parallelo, S1–S2) — owner EY

| # | Attività | Output | Blocca |
|---|---|---|---|
| N1 | Verifica legale ToS Brandwatch/Sprinklr/Apify/Serper sull'uso per **addestramento** + GDPR (pseudonimizzazione) | parere scritto | Task 6 su dati reali |
| N2 | Individuare 2 annotatori (≥1 esperto vigilanza/tutela) + slot 5–8 gg in S2–S4 | nomi e calendario | Task 9 |
| N3 | Compilare `ml/data/dizionario_enti_proxy.json` (Task 3) con 50–80 intermediari reali: denominazione, handle social, keyword. **Non inventare ABI/P.IVA**: lasciarli `null` se non verificati | JSON compilato | Task 5 |
| N4 | Export BW/Sprinklr (e job Apify/Serper) sul perimetro proxy, ultimi 12–24 mesi, social + news | file in `ml/data/raw/` | Task 5 |
| N5 | Dimensionamento Aruba (vCPU/RAM per inferenza; GPU UE a noleggio per training) | scelta istanze | S7 benchmark |

---

### Task 1: Scaffolding `ml/` + CI job leggero

**Files:**
- Create: `ml/reptech_ml/__init__.py`, `ml/tests/__init__.py`, `ml/tests/conftest.py`, `ml/pytest.ini`
- Create: `ml/requirements-core.txt`, `ml/requirements-train.txt`, `ml/README.md`
- Modify: `.gitignore`, `.github/workflows/ci.yml`

- [ ] **Step 1:** `ml/pytest.ini`:

```ini
[pytest]
testpaths = tests
addopts = -p no:cacheprovider
```

- [ ] **Step 2:** `ml/tests/conftest.py` — rende importabile il backend senza installarlo:

```python
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for p in (_ROOT / "ml", _ROOT / "backend"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
```

- [ ] **Step 3:** `ml/requirements-core.txt` = `-r ../backend/requirements.txt` (openpyxl, litellm già lì). `ml/requirements-train.txt`:

```
-r requirements-core.txt
bertopic>=0.16
sentence-transformers>=3.0
gensim>=4.3
scikit-learn>=1.5
```

- [ ] **Step 4:** `.gitignore` — aggiungere:

```
# ml: mai dati reali in git
ml/data/raw/
ml/data/corpus/
ml/data/labels/
ml/runs/
golden/
```

- [ ] **Step 5:** `.github/workflows/ci.yml` — nuovo job `ml` (stessa struttura del job `backend`, senza service Postgres):

```yaml
  ml:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - name: Install
        run: pip install -r ml/requirements-core.txt
      - name: Test
        working-directory: ml
        run: python -m pytest -q
```

- [ ] **Step 6:** `ml/tests/test_smoke.py`: `import reptech_ml; from app.metrics.dedup import norm_text` → verifica il path. Run: `cd ml && python -m pytest -q` → PASS.
- [ ] **Step 7:** Commit `chore(ml): scaffolding pacchetto reptech_ml + job CI`.

---

### Task 2: Classi di sentiment e regole di score (`labels.py`)

**Files:** Create `ml/reptech_ml/labels.py`; Test `ml/tests/test_labels.py`

**Interfaces (Produces):**
- `SENTIMENT_CLASSES = ("fortemente negativo","negativo","neutro","positivo","fortemente positivo")`
- `NEGATIVE_CLASSES = frozenset({"fortemente negativo","negativo"})`
- `CLASS_VALUES = (-1.0, -0.5, 0.0, 0.5, 1.0)`
- `CLASS_BOUNDS: dict[str, tuple[float, float]]` — intervallo di score ammesso per classe: FN [-1,-0.6], N (-0.6,-0.2], neutro (-0.2,0.2), P [0.2,0.6), FP [0.6,1]
- `normalize_label(s: str) -> str` (case/spazi/sinonimi: "molto negativo"→"fortemente negativo", "neutrale"→"neutro"; ignoto → `ValueError`)
- `score_to_class(score: float) -> str`
- `expected_score(probs: Sequence[float]) -> float` (Σ pₖ·vₖ)
- `coherent_score(label: str, score: float, source: str) -> float` — clamp nell'intervallo della classe, arrotondamento **2 decimali per `post`, 1 per `news`** (RF-SOCIAL-OBB-010 / RF-NEWS-OBB-004); se il clamp cade su un bordo aperto sposta di un ULP di arrotondamento verso l'interno.

- [ ] **Step 1: test** (estratto):

```python
from reptech_ml.labels import (score_to_class, coherent_score, expected_score,
                               normalize_label, SENTIMENT_CLASSES)

def test_score_to_class_bounds():
    assert score_to_class(-1.0) == "fortemente negativo"
    assert score_to_class(-0.6) == "fortemente negativo"
    assert score_to_class(-0.59) == "negativo"
    assert score_to_class(0.0) == "neutro"
    assert score_to_class(0.2) == "positivo"
    assert score_to_class(0.6) == "fortemente positivo"

def test_coherent_score_never_contradicts_label():
    for lab in SENTIMENT_CLASSES:
        for raw in (-1, -0.61, -0.4, 0, 0.4, 0.61, 1):
            for src in ("post", "news"):
                s = coherent_score(lab, raw, src)
                assert score_to_class(s) == lab

def test_decimals():
    assert coherent_score("negativo", -0.4444, "post") == -0.44
    assert coherent_score("negativo", -0.4444, "news") == -0.4

def test_expected_score():
    assert expected_score([0, 0, 1, 0, 0]) == 0.0
    assert expected_score([1, 0, 0, 0, 0]) == -1.0

def test_normalize_label_synonyms():
    assert normalize_label(" Molto Negativo ") == "fortemente negativo"
```

- [ ] **Step 2:** Run → FAIL (ImportError). **Step 3:** implementare. **Step 4:** PASS. **Step 5:** Commit `feat(ml): classi sentiment 5 livelli + score coerente col giudizio`.

---

### Task 3: Dizionari (Tematico + Enti) — schema, loader, proxy

**Files:**
- Create: `ml/reptech_ml/dictionaries.py`
- Create: `ml/data/dizionario_tematico_proxy.json`, `ml/data/dizionario_enti_proxy.json` (template, compilato da N3)
- Test: `ml/tests/test_dictionaries.py`

Il formato ufficiale arriverà al kick-off: definiamo il **nostro formato canonico** + un punto unico di adattamento (`load_*` accetta chiavi alternative) così il cambio di formato tocca solo il loader.

**Interfaces (Produces):**

```python
@dataclass(frozen=True)
class Topic:
    id: str; name: str; description: str
    keywords: tuple[str, ...]          # parole/espressioni (match lookaround, case-insensitive)
    exclude: tuple[str, ...] = ()      # espressioni che annullano il match (es. "nessuna truffa")
    examples: tuple[str, ...] = ()     # frasi di esempio (stadio 3: similarità)
    priority: int = 0                  # tie-break tra topic

@dataclass(frozen=True)
class Entity:
    id: str; name: str
    vat: str | None; abi: str | None
    accounts: dict[str, tuple[str, ...]]   # canale → handle (senza @, lowercase)
    keywords: tuple[str, ...]              # alias/nomi di ricerca
    category: str | None                   # classificazione di vigilanza
    stats: dict[str, float | None]         # reclami, esposti, ricorsi_abf, rapporti, impieghi, raccolta

def load_topics(path) -> list[Topic]        # valida: id unici, ≥1 keyword, keyword non vuote
def load_entities(path) -> list[Entity]    # valida: id unici, ≥1 tra keywords/accounts
def topics_to_taxonomy(topics) -> list[dict]   # → formato {id,name,keywords} di app.metrics.themes
```

Campi `Entity` = elenco a–l di RF-DIZ-OBB-001 (a denominazione, b P.IVA, c ABI, d account, e keyword, f–k statistiche, l classificazioni).

- [ ] **Step 1: test** — load dei due proxy committati; errore su id duplicati; errore su topic senza keyword; `topics_to_taxonomy` compatibile con `app.metrics.themes.assign_themes` (assegna "Ho subito una truffa con la carta" al topic truffe).
- [ ] **Step 2:** FAIL. **Step 3:** implementare loader + scrivere `dizionario_tematico_proxy.json` con **18 topic** (id stabili, 10–25 keyword ciascuno, 2–3 esempi):
  `truffe_phishing`, `furto_dati`, `frodi_carte_pagamenti`, `blocco_conto`, `commissioni_costi`, `mutui`, `prestiti_credito_consumo`, `estinzione_trasferimento_conto`, `assistenza_clienti`, `app_home_banking_disservizi`, `chiusura_cessione_sportelli`, `eventi_aziendali_fusioni`, `prodotti_investimento_critici`, `assicurazioni_polizze`, `criptoattivita`, `fintech_neobank`, `bonifici_pagamenti_istantanei`, `reclami_abf_esposti`.
  `dizionario_enti_proxy.json`: template con 3 voci d'esempio e **tutti i campi a–l**, valori non verificati a `null` (lo compila N3).
- [ ] **Step 4:** PASS. **Step 5:** Commit `feat(ml): dizionari Tematico/Enti — formato canonico, loader, proxy`.

---

### Task 4: Matching enti e mascheramento (`entities.py`)

**Files:** Create `ml/reptech_ml/entities.py`; Test `ml/tests/test_entities.py`

**Interfaces (Produces):**
- `EntityMatcher(entities)` con:
  - `match(text: str) -> list[EntityHit]` dove `EntityHit(entity_id, span, kind)` e `kind ∈ {"explicit","implicit"}`: **explicit** se l'handle `@handle` di un account dell'ente compare nel testo, **implicit** se compare solo nome/keyword (RF-SOCIAL-OBB-003). Regex lookaround `(?<!\w)…(?!\w)` come `app.metrics.themes._compile_matchers`, handle con `@` opzionale per il canale "explicit" solo se preceduto da `@`.
  - `mask(text: str, target_id: str | None) -> str`: sostituisce **tutte** le menzioni di enti con `[ENTE]`; se `target_id` è dato, il target diventa `[ENTE_TARGET]` e gli altri `[ENTE_ALTRO]` (input target-aware, spec §3.1).
  - `substitute(text: str, target_id: str, replacement_name: str) -> str` (servirà al bias test, spec §4.1).

- [ ] **Step 1: test**:

```python
def test_explicit_vs_implicit(matcher):
    hits = matcher.match("@bancaxyz ho chiamato al call center senza risposte")
    assert [(h.entity_id, h.kind) for h in hits] == [("xyz", "explicit")]
    hits = matcher.match("L'inchiesta su Banca XYZ è molto interessante")
    assert [(h.entity_id, h.kind) for h in hits] == [("xyz", "implicit")]

def test_no_substring_false_positive(matcher):
    assert matcher.match("bancaxyzabc non esiste") == []

def test_mask_target_aware(matcher):
    t = "Meglio Banca XYZ di Banca ABC"
    assert matcher.mask(t, "xyz") == "Meglio [ENTE_TARGET] di [ENTE_ALTRO]"
```

- [ ] **Step 2–4:** FAIL → implementare → PASS. **Step 5:** Commit `feat(ml): matching enti esplicito/implicito + mascheramento target-aware`.

---

### Task 5: Corpus builder (`corpus.py`)

**Files:** Create `ml/reptech_ml/corpus.py`, `ml/reptech_ml/cli.py`; Test `ml/tests/test_corpus.py` (+ fixture sintetica `ml/tests/fixtures/export_sample.csv`)

**Input:** file CSV nel formato **`GET /projects/{id}/export.csv`** di research-insight (header `id` + `FIELD_TYPES`) — così BW/Sprinklr/Apify passano prima dal wizard di ingest esistente (mapping già risolto) e il corpus builder legge un solo formato.

**Interfaces (Produces):**

```python
@dataclass
class CorpusRecord:
    uid: str               # sha1(source_file|id)
    source_type: str       # "post" | "news"   (da channel: news/web/blog/forum → news)
    channel: str | None
    lang: str | None
    published_at: str | None
    author_pseudo: str | None   # hmac-sha256(salt, author_handle.lower())[:16]; None se vuoto
    text: str              # testo originale (resta fuori da git)
    text_masked: str       # EntityMatcher.mask(text, target)
    target_entity: str | None
    mention_kind: str | None    # explicit | implicit
    tool_sentiment: float | None  # sentiment grezzo del tool (solo per stratificare, MAI come etichetta)

def build_corpus(paths, entities, *, salt: bytes, min_chars=3) -> tuple[list[CorpusRecord], dict]
def stratified_sample(records, n, *, neg_oversample=2.0, seed=13) -> list[CorpusRecord]
def write_jsonl(records, path) / read_jsonl(path)
```

Regole di esclusione (contate nel dict `stats` restituito, per il report):
1. testo vuoto o `< min_chars` (RF-NEWS-OBB-002: < 3 caratteri);
2. `spam is True` o `is_duplicate is True` dal backend;
3. near-duplicati **nel corpus** (chiave `norm_text` di `app.metrics.dedup`, si tiene il primo);
4. sponsorship: hashtag/marcatori `#adv #ad #sponsored #sponsorizzato #partnership "in collaborazione con"` (RF-SOCIAL-OBB-002);
5. news di quotazioni/rassegne: pattern titolo/testo (`"Borsa:"`, `"FTSE MIB"`, `"rassegna stampa"`, `"le notizie del giorno"`) e più di 4 enti diversi citati;
6. **nessun ente del dizionario** menzionato → escluso (il perimetro RepTech è da/verso enti vigilati).
Se un testo cita più enti, **target** = primo hit esplicito, altrimenti primo implicito.

`stratified_sample`: strati `(source_type, bucket_tool_sentiment)`; lo strato negativo (`tool_sentiment < -0.33`) pesato `neg_oversample` (i negativi valgono metà dei punti sentiment).

- [ ] **Step 1: test** — sulla fixture (20 righe sintetiche che coprono ogni regola): conteggi di `stats` per regola; nessun `author_handle` in chiaro nel record serializzato; stessa `salt` → stesso `author_pseudo`; campionamento deterministico dato `seed`; quota negativa del campione > quota nel corpus.
- [ ] **Step 2–4:** FAIL → implementare → PASS.
- [ ] **Step 5:** `cli.py` con sottocomando `corpus build --dict-enti … --in ml/data/raw/*.csv --out ml/data/corpus/corpus.jsonl --sample 40000` (salt da env `REPTECH_PSEUDO_SALT`, obbligatoria: assente → errore esplicito).
- [ ] **Step 6:** Commit `feat(ml): corpus builder — esclusioni capitolato, pseudonimizzazione, campione stratificato`.

---

### Task 6: Distillazione LLM (`labeling/`)

**Files:** Create `ml/reptech_ml/labeling/__init__.py`, `prompts.py`, `distill.py`; Test `ml/tests/test_distill.py`

**Interfaces (Produces):**

```python
PROMPT_VERSION = "v1"   # cambia ⇒ nuove etichette, mai sovrascritte

@dataclass
class Label:
    uid: str; labeler: str; prompt_version: str
    sentiment: str | None          # una di SENTIMENT_CLASSES
    rationale: str | None
    topics: tuple[str, ...]        # id del dizionario tematico, () = nessuno
    interlocution: bool | None     # l'utente manifesta un problema verso l'ente target

class Labeler(Protocol):
    name: str
    def label(self, batch: list[CorpusRecord], topics: list[Topic]) -> list[Label | None]: ...

class LiteLLMLabeler:          # usa app.ingest.ai.llm.complete(messages, model=...)
    def __init__(self, model: str, batch_size: int = 10): ...
class FakeLabeler:             # deterministico, per i test

def distill(records, labelers: list[Labeler], topics, out_dir, *, resume=True) -> Path
def merge(labels_a, labels_b) -> list[TrainingExample]
```

- Prompt (in `prompts.py`, versionato): lavora su `text_masked` (il modello vede `[ENTE_TARGET]`, **mai** nomi reali → coerente con l'addestramento), chiede JSON array con `{i, sentiment, rationale, topics, interlocution}`; definizioni operative delle 5 classi **identiche alle linee guida del golden** (Task 8) — una sola sorgente: `prompts.py` importa le definizioni da `ml/reptech_ml/guidelines.py`.
- Parsing difensivo come `LiteLLMSentimentScorer._parse` (regex non-greedy, lunghezza, classi valide via `normalize_label`, topic ignoti scartati); batch invalido → `None` per ogni elemento (ritentabile).
- Output **append-only** `ml/data/labels/<labeler>__<prompt_version>.jsonl`; `resume=True` salta gli `uid` già etichettati (job lunghi e interrompibili).
- `merge`: stessa classe → `weight=1.0`; classi adiacenti → classe più vicina a neutro con `weight=0.5`; distanza ≥2 o interlocuzione discordante → **coda di revisione** `review.jsonl`, escluso dal training. Topic = intersezione (unione con peso 0.5 sugli elementi non condivisi).

- [ ] **Step 1: test** — FakeLabeler; parsing di risposte malformate (testo extra, array corto, classe inventata); resume non ri-etichetta; tabella di merge (concordi/adiacenti/lontani); il prompt non contiene nomi del dizionario enti se il testo è mascherato.
- [ ] **Step 2–4:** FAIL → implementare → PASS.
- [ ] **Step 5:** CLI `label distill --corpus … --labelers anthropic/claude-sonnet-4-6,openai/gpt-4o --limit N`.
- [ ] **Step 6:** Commit `feat(ml): distillazione LLM a due etichettatori con merge pesato e coda di revisione`.
- [ ] **Step 7 (esecuzione, dopo N1+N4):** pilota su 500 testi → controllo manuale di 50 → eventuale `PROMPT_VERSION="v2"` → lancio su tutto il corpus. Annotare costo e tempo nel report di Task 12.

---

### Task 7: Tabelle punti B.2 rettificate (`points.py`)

**Files:** Create `ml/reptech_ml/eval/__init__.py`, `ml/reptech_ml/eval/points.py`; Test `ml/tests/test_points.py`

Fonte: All. B.2 V2 §4 (versione rettificata da Chiarimenti n.1). Input in **percentuale** (0–100).

```python
def points_precision(pct) -> int   # <50→0; [50,55)→1 … [90,95)→9; ≥95→10   (Tab. 4; stessa per F1 Tab. 6, coherence/diversity Tab. 7)
def points_recall(pct) -> int      # <60→0; [60,64)→1 … [92,96)→9; ≥96→10   (Tab. 5)
def points_misclassification(pct) -> int  # >20→0; (18,20]→1 … (2,4]→9; <2→10 (Tab. 8)
def points_unclassified(pct) -> int       # >30→0; (27,30]→1 … (3,6]→9; <3→10 (Tab. 9)
def requirement_points(*measure_points) -> float   # media aritmetica (B.2 Tab. 2)
def rdi_total(sent, unsup, rules) -> float; RDI_THRESHOLD = 6
```

Implementazione: `points_precision = 0 if p < 50 else min(10, int((p - 50) // 5) + 1)`; analoga per recall con base 60 e passo 4. Per MR/UR: `10 if v < lo else 0 if v > hi else 10 - ceil((v - lo) / step)`. **Ambiguità documentata**: i valori esatti 2% (MR) e 3% (UR) non rientrano in nessuna riga → **scelta conservativa = 9**. Arrotondare l'input a 6 decimali prima del confronto (errori float).

- [ ] **Step 1: test** tabellare su **tutti i bordi** di ogni tabella (es. precision 49.999→0, 50→1, 54.999→1, 55→2, 94.999→9, 95→10; recall 59.9→0, 60→1, 95.99→9, 96→10; MR 20.0→1, 20.01→0, 18→2, 4→9, 2→9, 1.99→10; UR 30→1, 30.1→0, 6→9, 3→9, 2.9→10) + `requirement_points(9,6,8)==7.666…` + `rdi_total`.
- [ ] **Step 2–4:** FAIL → implementare → PASS. **Step 5:** Commit `feat(ml): tabelle punti RDI (All. B.2 rettificato) con bordi testati`.

---

### Task 8: Linee guida di annotazione (sorgente unica)

**Files:** Create `ml/reptech_ml/guidelines.py`, `docs/reptech/linee-guida-annotazione.md`; Test `ml/tests/test_guidelines.py`

- `guidelines.py`: `SENTIMENT_DEFINITIONS: dict[str, str]` (definizione operativa + 2 esempi per classe), `INTERLOCUTION_DEFINITION`, `TOPIC_RULES` (topic primario = quello su cui verte la lamentela/notizia; "nessuno" se nessun topic del dizionario è centrale).
  Punti fermi: il sentiment è **verso `[ENTE_TARGET]`**, non il tono generale; ironia/sarcasmo → classe del significato inteso; notizia di cronaca su truffa *ai danni* dei clienti dell'ente = negativo verso l'ente solo se l'ente è indicato come responsabile/inadempiente; "fortemente" = accusa esplicita, danno economico concreto, linguaggio di rabbia forte o richiesta di intervento autorità.
- `docs/reptech/linee-guida-annotazione.md`: generato/allineato a mano dal modulo (stesso contenuto, più casi limite ed esempi) — è il documento consegnato agli annotatori.
- Test: ogni classe di `SENTIMENT_CLASSES` ha definizione ed esempi; `prompts.py` (Task 6) include letteralmente le definizioni (test di non-divergenza).
- [ ] Commit `docs(ml): linee guida di annotazione (sorgente unica per prompt e annotatori)`.

---

### Task 9: Golden set — campionamento, fogli di annotazione, accordo, split

**Files:** Create `ml/reptech_ml/golden.py`; Test `ml/tests/test_golden.py`

**Interfaces (Produces):**

```python
def sample_golden(records, labels_merged, n=1500, *, post_share=0.6, seed=7) -> list[CorpusRecord]
    # strati: source_type × classe distillata; sovracampiona fortemente neg/pos (≥12% ciascuna se disponibili)
    # esclude dal pool i testi finiti nel training set (nessuna contaminazione)
def write_annotation_sheet(records, topics, path, annotator: str) -> None
    # xlsx: colonne uid | testo (text_masked) | fonte | sentiment | topic_primario | topic_secondari | interlocuzione | note
    # data validation (dropdown) per sentiment/topic/interlocuzione; foglio "Linee guida" da guidelines.py;
    # ordine righe mescolato per annotatore (seed diverso) per evitare effetti d'ordine
def read_annotation_sheet(path) -> dict[str, Annotation]     # valida valori, segnala righe vuote
def agreement(a: dict, b: dict) -> dict
    # sentiment: accordo esatto, accordo ±1, Cohen κ con pesi quadratici; topic primario: κ nominale;
    # interlocuzione: κ; matrice di confusione 5×5
def adjudication_sheet(a, b, path) -> int   # solo i disaccordi, per l'esperto; ritorna quanti
def finalize(a, b, adjudicated, *, tune_size=1000, seed=7) -> tuple[list[GoldItem], list[GoldItem]]
    # split tune/test fisso e stratificato; scrive golden/tune.xlsx e golden/test.xlsx
```

- κ pesato implementato in puro Python (matrice osservata/attesa, pesi `(i-j)²/(k-1)²`); test con casi noti (accordo perfetto → 1.0; casuale indipendente → ~0; esempio numerico calcolato a mano).
- **Soglia di qualità** (da riportare, non bloccante in codice): κ pesato sentiment ≥ 0.70; sotto → rivedere linee guida prima di proseguire.
- [ ] **Step 1: test** — round-trip scrittura/lettura del foglio (openpyxl), dropdown presenti, valori invalidi segnalati, κ su casi noti, split deterministico e senza sovrapposizione tune/test, nessun uid del training nel golden.
- [ ] **Step 2–4:** FAIL → implementare → PASS. **Step 5:** CLI `golden sample|sheets|agreement|adjudicate|finalize`.
- [ ] **Step 6:** Commit `feat(ml): golden set — campione stratificato, fogli xlsx, κ pesato, split tune/test`.
- [ ] **Step 7 (esecuzione S2–S4, con N2):** annotazione doppia → `agreement` → adjudicazione → `finalize`. Report κ nel Task 12.

---

### Task 10: Metriche dell'harness (`eval/metrics.py`)

**Files:** Create `ml/reptech_ml/eval/metrics.py`; Test `ml/tests/test_metrics.py`

```python
# Sentiment (RF-IA-MON-OBB-002, QUAN-001)
def negative_precision_recall(y_true, y_pred) -> tuple[float, float]   # classi {FN,N} aggregate, in %
def macro_f1(y_true, y_pred, *, weighted=False) -> float               # in %; classi = unione true∪pred
# Topic rule-based (QUAN-003)
def topic_rates(gold, pred, *, none="__none__", gold_none_is_correct_unclassified=True) -> dict
    # unclassified = pred==none / N
    # misclassified = pred!=none and pred!=gold / N   (gold==none e pred!=none conta come misclassified)
    # variante gold_none_is_correct_unclassified=False: i pred==none con gold==none NON contano come unclassified
# Topic non supervisionato (QUAN-002)
def topic_diversity(topics_words: list[list[str]], top_k=25) -> float  # parole uniche / (K·top_k), in %
def coherence_npmi(topics_words, docs_tokens, top_n=10) -> float        # media NPMI su coppie, co-occorrenza per documento, eps=1e-12; ritorna raw [-1,1]
def coherence_umass(topics_words, docs_tokens, top_n=10) -> float       # raw
def coherence_cv(topics_words, docs_tokens, top_n=10) -> float | None   # via gensim se installato, else None
def to_percent_coherence(raw, kind) -> float   # npmi: (raw+1)/2·100 ; cv: raw·100 ; umass: None (non mappabile) — mapping PROVVISORIO finché la Banca non chiarisce (spec §5.1)
def bootstrap_ci(fn, *arrays, n=1000, seed=0, alpha=0.05) -> tuple[float, float]
```

- [ ] **Step 1: test** — casi calcolati a mano: 10 predizioni con 3 negativi → precision/recall attesi; macro-F1 vs esempio noto (confrontabile con sklearn se installato → test aggiuntivo `skipif`); `topic_rates` nelle due varianti; diversity su topic con parole ripetute; NPMI = 1 per due parole sempre co-occorrenti, ≈ -1 per mai co-occorrenti; `coherence_cv` skip se gensim assente.
- [ ] **Step 2–4:** FAIL → implementare → PASS. **Step 5:** Commit `feat(ml): metriche RDI — sentiment, topic rule-based (2 varianti), diversity/coherence`.

---

### Task 11: Harness Excel→Excel (`eval/harness.py`)

**Files:** Create `ml/reptech_ml/eval/harness.py`, `ml/reptech_ml/eval/predictors.py`; Test `ml/tests/test_harness.py`

**Contratto I/O (RF-IA-MON-OBB-001):** colonna 1 = testo; colonne successive opzionali (`intermediario`, `topic_atteso`, `sentiment_atteso` …). Output = **stesso file + colonne aggiunte** (`sentiment_giudizio`, `sentiment_score`, `topic`, `topic_confidenza`, `evidenze`), nessuna colonna di input modificata o riordinata.

```python
class Predictor(Protocol):
    task: str          # "sentiment" | "topic_rules" | "topic_unsup"
    version: str       # es. "baseline-llm@2026-10-01"
    def predict(self, texts: list[str], extra: list[dict]) -> list[dict]: ...
    # topic_unsup: può restituire anche .topics_words (list[list[str]]) via attributo dopo predict

def run(in_path, out_path, predictor, *, gold_col=None, report_path=None) -> RunResult
    # legge con openpyxl, predice a batch, scrive out, misura tempo totale e testi/s;
    # se gold_col: calcola metriche (Task 10) + punti (Task 7) + bootstrap CI; report xlsx (foglio Metriche, foglio Confusione, foglio Errori = 200 peggiori)
def simulate_rdi(golden_test_path, predictors: dict[str, Predictor], *, budget_minutes=30) -> RdiReport
    # esegue i 3 task sul golden test, somma i punti, confronta con RDI_THRESHOLD e margine (+3), verifica il budget di tempo
```

- Controlli automatici post-run (spec §4.2): righe in = righe out; classi ammesse; decimali dello score coerenti con la fonte; nessuna cella vuota nelle colonne di output.
- [ ] **Step 1: test** — con `FakePredictor`: preservazione delle colonne di input (anche con celle vuote e colonne extra), righe in=out, report con punti corretti su un gold sintetico, violazione dei controlli → eccezione esplicita, `simulate_rdi` somma e soglia.
- [ ] **Step 2–4:** FAIL → implementare → PASS. **Step 5:** CLI `eval run --task … --model … in.xlsx out.xlsx [--gold-col …]` e `eval rdi --golden golden/test.xlsx`.
- [ ] **Step 6:** Commit `feat(ml): harness Excel→Excel con metriche, punti B.2 e simulazione RDI`.

---

### Task 12: Baseline e report "distanza dalla soglia"

**Files:** Create `ml/reptech_ml/baselines/__init__.py`, `llm_sentiment.py`, `rules_topics.py`, `bertopic_default.py`; Test `ml/tests/test_baselines.py`; Doc `docs/reptech/baseline-s4.md`

Tre baseline, **tutte** dietro l'interfaccia `Predictor` del Task 11:
1. **`LLMSentimentBaseline`** — riusa `LiteLLMLabeler` del Task 6 (solo campo sentiment): misura il "tetto LLM" ed è anche il futuro backend `llm` del router. Test con Fake.
2. **`RulesTopicBaseline`** — `topics_to_taxonomy` + matcher lookaround (stesso motore di `assign_themes`) + `exclude`; topic primario = più keyword colpite, tie-break `priority`; nessun match → `__none__`. È lo **stadio 1** della spec §3.3: il suo UR/MR dice quanto serve lo stadio 2/3.
3. **`BERTopicDefaultBaseline`** — BERTopic con parametri di default + embedding multilingue, stopword IT; espone `topics_words`. Test `pytest.importorskip("bertopic")` su 200 testi sintetici (solo che giri e restituisca K≥2 topic).

- [ ] **Step 1–4:** test → FAIL → implementare → PASS. Commit `feat(ml): baseline — sentiment LLM, topic a regole, BERTopic default`.
- [ ] **Step 5 (esecuzione a fine S4):** `eval rdi --golden golden/test.xlsx` con le 3 baseline; compilare `docs/reptech/baseline-s4.md`:
  - punti per misura e per requisito, totale vs soglia 6 e vs target interno 9, con intervalli bootstrap;
  - κ del golden (Task 9), statistiche corpus (Task 5), costo/tempo distillazione (Task 6);
  - tempo per 10k testi della baseline e proiezione su CPU;
  - **gap analysis per misura** → priorità di S4–S7 (encoder ordinale, taratura BERTopic, stadi 2–3 topic).
- [ ] **Step 6:** Commit `docs(reptech): report baseline S4 — distanza dalla soglia RDI`.

---

## Verifica finale (controller, dopo tutti i task)

- [ ] `cd ml && python -m pytest -q` verde (senza deps train); con `requirements-train.txt` verdi anche i test opzionali.
- [ ] `cd backend && pytest -q` invariato (nessun file backend toccato: `git diff --stat origin/main -- backend/` vuoto).
- [ ] `git status` pulito da dati: nessun file in `ml/data/raw|corpus|labels`, `golden/`, `ml/runs/` tracciato.
- [ ] Review whole-branch (lezione del ledger: i bug di sistema li trova la review finale, non quelle per-task) con focus su: contaminazione training↔golden, pseudonimizzazione, bordi delle tabelle punti, preservazione colonne dell'harness.
- [ ] Aggiornare `CLAUDE.md` con un bullet "RepTech motore AI — S1–4".

## Dipendenze tra task

```
T1 ─┬─ T2 ─┬─ T6 ─┬─ T9 ─┐
    ├─ T3 ─┤      │      ├─ T12
    │      └─ T4 ─┴─ T5 ─┘
    ├─ T7 ──────────── T10 ─ T11 ─ T12
    └─ T8 ─── (T6, T9)
```
T7, T8, T10 sono indipendenti dai dati reali → si possono sviluppare subito, in parallelo a N1–N4.
