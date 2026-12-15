# Classificazione testi Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trasformare «Valutazione su dataset» in **Classificazione testi**: un giro in 4 passi (Dati → Elaborazione → Revisione → Consegna) in cui, a elaborazione finita, una persona rivede i casi incerti con gli elementi per valutarli e consegna i CSV e la metodologia «con correzioni» o «solo modello».

**Architecture:** Il worker calcola durante il giro i casi incerti e gli elementi per valutarli (nuovo modulo puro `core/rdi/review.py`, chiamato dal runner a fine di ogni task con ciò che il runner ha già: probabilità del motore locale, risposte grezze dell'LLM, embedding) e salva con il giro `rdi_run.review` e gli output completi `rdi_run.predictions`. Le decisioni umane vanno nella nuova tabella `rdi_correction` (mai sugli output del modello); `app/reptech/rdi_review.py` le valida, le applica e rigenera al volo CSV, controlli §7, metodologia (nuova sezione «Revisione umana») e zip. Un nuovo router `app/api/rdi_review.py` espone revisione, registro e consegna; il download esistente accetta `version=corrected|model`. Il frontend sostituisce schede e wizard con un elenco dei giri e un'area di lavoro a tutta altezza (intestazione + stepper, area che scorre, barra in basso con soli pulsanti), un file per passo, scorciatoie da tastiera in una funzione pura.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2.0, Alembic, numpy/scikit-learn (solo worker), LiteLLM; React 18 + TypeScript + Vite + Tailwind, design system interno (`@/design-system`), vitest senza jsdom (`renderToStaticMarkup` + funzioni pure).

---

## Errata (dopo la revisione del blocco 1 — valgono su tutto il piano)

1. **`rdi_correction.user` si chiama `decided_by`** (parola riservata su Postgres). Ovunque il piano usa
   `user` per una correzione (Task 2, 10, 11, 17, 19, 23, 25: campo del modello, parametro di
   `save_decision`, chiave JSON delle API e dei tipi TypeScript, colonna «Autore» del registro), usare
   `decided_by`. I test dei Task 10 e 12 passano chi decide per posizione e non cambiano.
2. **Vicini del training:** non usare `RV.nearest_train(q, RV.similarity(...))` (Task 6, righe con
   `nearest_train`): costruisce la matrice completa test × training. Usare
   `RV.train_neighbors(train_texts, train_labels, query_texts, emb_tr, emb_q, k=3, block=512)`, che calcola i
   vicini solo per i casi tenuti dopo il limite, a blocchi.
3. `delete_run` cancella già le correzioni del giro (Task 13 non deve aggiungerlo di nuovo).

## Scadenza del 17/12

Ogni task è marcato **[17]** (necessario per la prova) o **[dopo]** (rinviabile senza perdere il percorso: il giro funziona e la consegna resta corretta). Se il tempo stringe si saltano i task [dopo] nell'ordine in cui compaiono; il piano copre comunque tutta la specifica.

| Task | Contenuto | Priorità |
|---|---|---|
| 1 | Parametri «Revisione» nello schema RDI e in `RunConfig` | [17] |
| 2 | Modello dati e migrazione `d0e1f2a3b4c5` | [17] |
| 3 | `review.py`: casi incerti del sentiment, post simili del training | [17] |
| 4 | `review.py`: casi incerti dei topic | [17] |
| 5 | `review.py`: casi incerti del topic modeling | [17] |
| 6 | Runner: risposte grezze dell'LLM, `review` e `predictions` nel report | [17] |
| 7 | Passata delle motivazioni dell'LLM | [dopo] |
| 8 | Worker: salvataggio di `review`/`predictions`, avanzamento dal vivo | [17] |
| 9 | `rdi_review.py`: validazione e applicazione delle correzioni (puro) | [17] |
| 10 | `rdi_review.py`: decisioni nel DB, casi da rivedere, registro | [17] |
| 11 | Metodologia: sezione «Revisione umana» | [17] |
| 12 | `rdi_review.py`: consegna rigenerata (CSV, §7, metodologia, golden) | [17] |
| 13 | Router della revisione, audit `rdi.review`, eliminazione in cascata | [17] |
| 14 | Download `version=corrected|model` | [17] |
| 15 | «Riprova», profilo e «Dati reali» nel giro, anteprima di 6 righe | [17] |
| 16 | Endpoint dei kit di prova | [17] (la Prova generale del 16/12 passa da qui) |
| 17 | Frontend: API e tipi | [17] |
| 18 | Frontend: «Classificazione testi», pagina a tutta altezza, parametri «Revisione» in Modelli AI | [17] |
| 19 | Frontend: logica pura dei passi e delle scorciatoie | [17] |
| 20 | Frontend: intestazione, stepper, barra in basso | [17] |
| 21 | Frontend: passo 2 «Elaborazione» | [17] |
| 22 | Frontend: passo 1 «Dati» (con «Kit di prova») | [17] |
| 23 | Frontend: coda dei casi, elementi per valutare, decisione | [17] |
| 24 | Frontend: passo 3 «Revisione» con tastiera | [17] |
| 25 | Frontend: passo 4 «Consegna» con scelta della versione | [17] |
| 26 | Frontend: elenco dei giri, area di lavoro, collegamenti; via wizard e vista vecchia | [17] |
| 27 | Documentazione d'uso e verifica finale (suite complete, prova locale sul set realistico) | [17] |

Il rilascio su Azure **non** fa parte del piano: richiede la conferma dell'utente.

## Decisioni prese dove la specifica è ambigua o urta il codice

1. **Soglie come interi in centesimi.** Lo schema RDI accetta solo interi (`validate_values` fa `int(v)`). `review_margin=15`, `review_band=15`, `review_tm_sim=30` sono centesimi (0,15 / ±15% della soglia / 0,30); `run_config` divide per 100. `review_rationale_timeout=60` è in secondi (0 = nessuna motivazione).
2. **«Probabilità usate per la decisione finale».** Quando vince un motore LLM puro non esistono probabilità; quando vince la combinazione LLM+locale la decisione usa un punteggio misto. Si mostrano sempre le probabilità (e per i topic le soglie) del **miglior motore locale**, con il verdetto dell'LLM accanto; l'interfaccia lo dichiara («Probabilità del modello locale»). Il criterio «margine» del sentiment e «banda di soglia» dei topic usa quindi le probabilità locali.
3. **Limite di 200 casi per task.** La specifica stima «≤ 200 casi»: `review.py` tiene i 200 più incerti per task (`MAX_CASES`) e salva anche quanti ne ha trovati (`found`).
4. **Correzioni su qualunque post del test.** L'API accetta una decisione per ogni `post_id` del test (422 se non esiste), non solo per i casi segnalati; l'interfaccia propone solo i casi incerti.
5. **Topic corretti e propagazione.** Più di 5 topic indicati → 422; poi si aggiungono i genitori obbligatori (`Taxonomy.close`); se così si supera 5 → 422 con il motivo. Il valore salvato è quello già propagato.
6. **«Confermato» lo decide il server.** `confirmed_model` = (valore normalizzato == output del modello). Il registro delle correzioni e la metodologia elencano solo le correzioni vere; le conferme contano come «rivisti».
7. **Controlli §7 della Consegna.** Servono prima di scaricare, quindi c'è un endpoint in più: `GET /rdi/runs/{id}/delivery?version=` (controlli, contatori, golden della versione, nomi dei topic del task 3).
8. **«Riprova» crea un nuovo giro** con gli stessi file e la stessa configurazione (`POST /rdi/runs/{id}/retry`); il giro fallito resta nell'elenco.
9. **Avanzamento per task.** Il runner comunica solo `(messaggio, frazione)`; le righe per task si ricavano dagli intervalli di frazione già usati dal runner (sentiment 0,20–0,40, topic 0,40–0,60, topic modeling 0,60–0,90). Chiamate LLM, errori, tempo medio e casi incerti trovati finora arrivano in `progress.llm` e `progress.incerti` (nuovo argomento `live` del runner).
10. **«Kit di prova».** Il passo 1 carica i file di un kit finto (nuovo `GET /rdi/kit/{A|B|C}`, file in base64) e lancia la «Prova generale» esistente (`POST /rdi/rehearsal`); la scaletta del giorno passa nella pagina dell'elenco.
11. **Nomi dei file.** L'anteprima mostrava `task1_sentiment.csv` ecc.: restano i nomi veri dei file di consegna (`predizioni_classificazione.csv`, `assegnazioni_topic_modeling.csv`, `descrizione_topic_modeling.csv`), fissati dal §6.
12. **Colonna `user`.** Il nome è quello della specifica; SQLAlchemy lo mette tra virgolette su Postgres (parola riservata).

## Struttura dei file

**Backend (da `backend/`)**

| File | Stato | Responsabilità |
|---|---|---|
| `app/models/rdi.py` | modifica | colonne `RdiRun.review`, `RdiRun.predictions`; nuovo modello `RdiCorrection` |
| `app/models/__init__.py` | modifica | esporta `RdiCorrection` |
| `alembic/versions/d0e1f2a3b4c5_rdi_review.py` | nuovo | migrazione (2 colonne + tabella `rdi_correction`) |
| `app/reptech/core/rdi/review.py` | nuovo | casi incerti ed elementi per valutare per i tre task; passata delle motivazioni (puro, numpy/sklearn pigri) |
| `app/reptech/core/rdi/llm.py` | modifica | `raw_test` (risposte grezze sul test), `seconds` (tempo delle chiamate), `rationales()` |
| `app/reptech/core/rdi/runner.py` | modifica | `RunConfig` con i parametri di revisione; `run(..., live=)` calcola `review` e `predictions` |
| `app/reptech/core/rdi/methodology.py` | modifica | `review_section()` e `render(..., review=)` |
| `app/reptech/rdi_jobs.py` | modifica | schema «Revisione», `run_config`, `process()` salva revisione e avanzamento dal vivo, `retry_run`, profilo nel giro, anteprima 6 righe |
| `app/reptech/rdi_review.py` | nuovo | decisioni (validazione, salvataggio, ripristino), casi da rivedere, registro, consegna rigenerata |
| `app/api/rdi.py` | modifica | `_run_out` (live, profilo, dati reali), download con `version`, `retry`, `kit`, cancellazione delle correzioni |
| `app/api/rdi_review.py` | nuovo | `GET/PUT/DELETE /rdi/runs/{id}/review…`, `/corrections`, `/delivery` |
| `app/main.py` | modifica | registra il nuovo router |
| `app/security/audit.py` | modifica | etichetta dell'evento `rdi.review` |
| `tests/test_rdi_review_core.py` | nuovo | casi incerti su dati sintetici, runner, motivazioni |
| `tests/test_rdi_review_store.py` | nuovo | modello dati, validazione, decisioni, registro, metodologia |
| `tests/test_rdi_review_api.py` | nuovo | API su un giro vero (worker locale), download per versione, retry, kit |
| `tests/test_rdi_product.py` | modifica | runner finti con `live`, anteprima di 6 righe, giro completo con revisione |
| `CLAUDE.md`, `AGENTS.md` | modifica | riga «Migrazioni» |

**Frontend (da `frontend/`)**

| File | Stato | Responsabilità |
|---|---|---|
| `src/api.ts` | modifica | tipi e funzioni di revisione, registro, consegna, retry, kit; `downloadRdi(id, file?, version?)` |
| `src/components/layout/Sidebar.tsx` | modifica | voce «Classificazione testi» |
| `src/App.tsx` | modifica | titolo, pagina `rt-rdi` a tutta altezza, intento «new» da Modelli AI |
| `src/components/settings/ai/aiHelpers.ts` | modifica | gruppo «Revisione» tra i Motori RDI |
| `src/components/reptech/rdi/RdiSection.tsx` | riscritto | sceglie fra elenco dei giri e area di lavoro |
| `src/components/reptech/rdi/RdiRehearsal.tsx` | modifica | import da `run/format`, testi della scaletta aggiornati |
| `src/components/reptech/rdi/RdiWizard.tsx`, `RdiRunView.tsx` | eliminati | sostituiti dai passi |
| `src/components/reptech/rdi/run/format.ts` | nuovo | etichette di stato, tempi, formattazione dei valori |
| `src/components/reptech/rdi/run/Readiness.tsx` | nuovo | semafori worker/LLM/embedding (spostati da `RdiSection`) |
| `src/components/reptech/rdi/run/steps.ts` | nuovo | passi raggiungibili, barra in basso, righe per task, stima del tempo (puro) |
| `src/components/reptech/rdi/run/reviewKeys.ts` | nuovo | tasto → azione, filtri, caso successivo, topic attivati (puro) |
| `src/components/reptech/rdi/run/draft.ts` | nuovo | bozza del nuovo giro, override, riepiloghi dell'anteprima (puro) |
| `src/components/reptech/rdi/run/Stepper.tsx` | nuovo | stepper 1-4 |
| `src/components/reptech/rdi/run/BottomBar.tsx` | nuovo | barra in basso con soli pulsanti |
| `src/components/reptech/rdi/run/RunHeader.tsx` | nuovo | breadcrumb, nome, riepilogo, badge, tempo, stepper |
| `src/components/reptech/rdi/run/DataStep.tsx` | nuovo | passo 1 (file, anteprima, colonne, configurazione, dati reali, distribuzione, kit) |
| `src/components/reptech/rdi/run/ProcessingStep.tsx` | nuovo | passo 2 |
| `src/components/reptech/rdi/run/ReviewQueue.tsx` | nuovo | elenco dei casi con filtri |
| `src/components/reptech/rdi/run/EvidencePanel.tsx` | nuovo | post ed elementi per valutare (per task) |
| `src/components/reptech/rdi/run/DecisionPanel.tsx` | nuovo | scelta, motivazione, conferma/salta/ripristina |
| `src/components/reptech/rdi/run/ReviewStep.tsx` | nuovo | passo 3: schede, stato, tastiera |
| `src/components/reptech/rdi/run/DeliveryStep.tsx` | nuovo | passo 4 e scelta della versione |
| `src/components/reptech/rdi/run/RunList.tsx` | nuovo | pagina d'arrivo: elenco dei giri, «Nuovo giro», scaletta |
| `src/components/reptech/rdi/run/RunWorkspace.tsx` | nuovo | area di lavoro a tutta altezza, polling, azioni della barra |
| `src/components/reptech/rdi/run/testFixtures.ts` | nuovo | dati iniettati per i test |
| `src/components/reptech/rdi/run/*.test.ts(x)` | nuovi | test vitest |

Comandi di test (sempre dalla cartella indicata):
- backend: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/<file>`
- frontend: `cd frontend && npx vitest run <percorso>`, `npx tsc --noEmit -p .`, `npm run build`

---

## Task 1: Parametri «Revisione» nello schema RDI e in `RunConfig` [17]

**Files:**
- Modify: `backend/app/reptech/rdi_jobs.py` (lista `SCHEMA`, funzione `run_config`)
- Modify: `backend/app/reptech/core/rdi/runner.py` (dataclass `RunConfig`)
- Test: `backend/tests/test_rdi_product.py`

- [ ] **Step 1: Test che fallisce** — in fondo a `backend/tests/test_rdi_product.py`:

```python
def test_review_settings_in_schema_and_run_config():
    by_key = {f["key"]: f for f in J.SCHEMA}
    for k in ("review_margin", "review_band", "review_tm_sim", "review_rationale_timeout"):
        assert by_key[k]["group"] == "Revisione" and by_key[k]["type"] == "number"
    assert (J.DEFAULTS["review_margin"], J.DEFAULTS["review_band"], J.DEFAULTS["review_tm_sim"],
            J.DEFAULTS["review_rationale_timeout"]) == (15, 10, 30, 60)
    cfg = J.run_config({**J.DEFAULTS, "review_margin": 20})
    assert cfg.review_margin == 0.20 and cfg.review_band == 0.10 and cfg.review_tm_sim == 0.30
    assert cfg.review_rationale_timeout == 60.0
    assert J.run_config({"seed": 1}).review_margin == 0.15            # giri vecchi senza le chiavi nuove
    with pytest.raises(J.SettingsError):
        J.validate_values({"review_margin": 80})
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_product.py -k review_settings`
Expected: FAIL con `KeyError: 'review_margin'`.

- [ ] **Step 3: Campi in `RunConfig`** — in `backend/app/reptech/core/rdi/runner.py`, dentro `@dataclass class RunConfig`, dopo `taxonomy_fields: dict | None = None`:

```python
    review_margin: float = 0.15                        # sentiment: margine fra le prime due classi sotto cui è incerto
    review_band: float = 0.10                          # topic: distanza dalla soglia entro cui è incerto
    review_tm_sim: float = 0.30                        # topic modeling: similarità minima al centroide del topic
    review_rationale_timeout: float = 60.0             # secondi per le motivazioni dell'LLM (0 = nessuna)
```

- [ ] **Step 4: Voci dello schema** — in `backend/app/reptech/rdi_jobs.py`, nella lista `SCHEMA`, subito dopo la voce `tm_sizes` (prima di `unclassified_mode`):

```python
    {"key": "review_margin", "group": "Revisione", "type": "number", "default": 15, "min": 0, "max": 50,
     "label": "Sentiment: margine minimo (centesimi)",
     "description": "Un post è da rivedere se le due classi più probabili distano meno di così (15 = 0,15) oppure se "
                    "modello locale e LLM non concordano."},
    {"key": "review_band", "group": "Revisione", "type": "number", "default": 10, "min": 0, "max": 50,
     "label": "Topic: banda attorno alla soglia (centesimi)",
     "description": "Un post è da rivedere se almeno un topic ha probabilità entro questa distanza dalla sua soglia "
                    "(10 = ±0,10), se locale e LLM divergono su un topic o se il post resta senza topic."},
    {"key": "review_tm_sim", "group": "Revisione", "type": "number", "default": 30, "min": 0, "max": 100,
     "label": "Topic modeling: similarità minima al topic (centesimi)",
     "description": "Oltre agli outlier (-1) sono da rivedere i post con similarità al centro del proprio topic sotto "
                    "questo valore (30 = 0,3)."},
    {"key": "review_rationale_timeout", "group": "Revisione", "type": "number", "default": 60, "min": 0, "max": 600,
     "label": "Motivazioni dell'LLM: tempo massimo (secondi)",
     "description": "A fine giro l'LLM spiega in breve i casi incerti di sentiment e topic; oltre questo tempo si chiude "
                    "senza le motivazioni restanti. 0 = nessuna motivazione."},
```

- [ ] **Step 5: `run_config`** — in `rdi_jobs.run_config`, sostituire il `return RunConfig(...)` con:

```python
    return RunConfig(embedding_model=v["embedding_model"] or None, sentiment_engine=v["sentiment_engine"],
                     topic_engine=v["topic_engine"], llm_model=v["llm_model"] or None,
                     unclassified_mode=v["unclassified_mode"], seed=int(v["seed"]),
                     tm_sizes=_parse_sizes(v["tm_sizes"]), llm_topic_names=bool(v["llm_topic_names"]),
                     train_columns=v.get("train_columns") or None, test_columns=v.get("test_columns") or None,
                     review_margin=int(v["review_margin"]) / 100, review_band=int(v["review_band"]) / 100,
                     review_tm_sim=int(v["review_tm_sim"]) / 100,
                     review_rationale_timeout=float(v["review_rationale_timeout"]))
```

- [ ] **Step 6: Eseguire, deve passare; poi tutta la suite RDI**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_product.py tests/test_ai_config.py`
Expected: PASS (tutti).

- [ ] **Step 7: Commit**

```bash
git add backend/app/reptech/rdi_jobs.py backend/app/reptech/core/rdi/runner.py backend/tests/test_rdi_product.py
git commit -m "feat(rdi): parametri della revisione dei casi incerti (gruppo Revisione)"
```

---

## Task 2: Modello dati e migrazione `d0e1f2a3b4c5` [17]

**Files:**
- Modify: `backend/app/models/rdi.py`, `backend/app/models/__init__.py`
- Create: `backend/alembic/versions/d0e1f2a3b4c5_rdi_review.py`
- Modify: `CLAUDE.md`, `AGENTS.md` (riga «Migrazioni»)
- Test: `backend/tests/test_rdi_review_store.py`

- [ ] **Step 1: Test che fallisce** — creare `backend/tests/test_rdi_review_store.py`:

```python
"""Revisione dei casi incerti: modello dati, decisioni, registro, metodologia."""
from __future__ import annotations

import json

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import RdiCorrection
from app.reptech import rdi_jobs as J

JUNK = {"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")}


def test_run_has_review_columns_and_corrections_are_unique(db, db_org_id):
    run = J.create_run(db, db_org_id, files=JUNK, overrides=None, label=None, user=None)
    assert run.review is None and run.predictions is None
    run.review, run.predictions = {"version": 1, "tasks": {}}, {"ids": ["1"]}
    db.add(RdiCorrection(run_id=run.id, task="sentiment", post_id="1", value="negativo", confirmed_model=False))
    db.commit()
    db.refresh(run)
    assert run.review["version"] == 1 and run.predictions["ids"] == ["1"]
    db.add(RdiCorrection(run_id=run.id, task="sentiment", post_id="1", value="neutro"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    c = db.query(RdiCorrection).one()
    assert c.value == "negativo" and c.confirmed_model is False and c.created_at is not None


def test_alembic_single_head_is_the_review_migration():
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    assert ScriptDirectory.from_config(Config("alembic.ini")).get_heads() == ["d0e1f2a3b4c5"]
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_store.py`
Expected: FAIL con `ImportError: cannot import name 'RdiCorrection'`.

- [ ] **Step 3: Modello** — in `backend/app/models/rdi.py`:
  - riga d'import SQLAlchemy:
    ```python
    from sqlalchemy import (JSON, Boolean, DateTime, ForeignKey, Index, Integer, LargeBinary, String, Text,
                            UniqueConstraint, func)
    ```
    e `from typing import Any` sotto `from datetime import datetime`;
  - in `class RdiRun`, dopo `result_zip`:
    ```python
    # revisione (Classificazione testi): casi incerti con gli elementi per valutarli e output completi del modello
    # per rigenerare i file con le correzioni senza rieseguire il giro (None nei giri precedenti)
    review: Mapped[dict | None] = mapped_column(JSON, default=None)
    predictions: Mapped[dict | None] = mapped_column(JSON, default=None)
    ```
  - dopo la classe `RdiRun`:
    ```python
    class RdiCorrection(Base):
        """Decisione di una persona su un caso del test (passo «Revisione»). Non tocca gli output del modello
        (`RdiRun.predictions`): i file si rigenerano applicando le decisioni. Una sola decisione per
        (giro, task, post): l'ultima sostituisce la precedente."""
        __tablename__ = "rdi_correction"
        __table_args__ = (UniqueConstraint("run_id", "task", "post_id", name="uq_rdi_correction_case"),)

        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        run_id: Mapped[int] = mapped_column(ForeignKey("rdi_run.id", ondelete="CASCADE"), index=True)
        task: Mapped[str] = mapped_column(String(20))               # sentiment | topic | topic_modeling
        post_id: Mapped[str] = mapped_column(Text)
        value: Mapped[Any] = mapped_column(JSON)                    # etichetta, lista di topic o id del topic
        confirmed_model: Mapped[bool] = mapped_column(Boolean, default=False)
        note: Mapped[str | None] = mapped_column(Text, default=None)
        user: Mapped[str | None] = mapped_column(Text, default=None)
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ```
- In `backend/app/models/__init__.py`: `from app.models.rdi import AiConfig, RdiCorrection, RdiRun, RdiSettings, WorkerHeartbeat` e aggiungere `"RdiCorrection"` a `__all__`.

- [ ] **Step 4: Migrazione** — creare `backend/alembic/versions/d0e1f2a3b4c5_rdi_review.py`:

```python
"""Revisione dei casi incerti (Classificazione testi): review e predictions sul giro, tabella delle correzioni

Solo aggiunte: due colonne nullable e una tabella nuova.

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
Create Date: 2026-12-11

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d0e1f2a3b4c5"
down_revision: Union[str, Sequence[str], None] = "c9d0e1f2a3b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("rdi_run", sa.Column("review", sa.JSON(), nullable=True))
    op.add_column("rdi_run", sa.Column("predictions", sa.JSON(), nullable=True))
    op.create_table(
        "rdi_correction",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("rdi_run.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task", sa.String(20), nullable=False),
        sa.Column("post_id", sa.Text(), nullable=False),
        sa.Column("value", sa.JSON(), nullable=True),
        sa.Column("confirmed_model", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("user", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.UniqueConstraint("run_id", "task", "post_id", name="uq_rdi_correction_case"),
    )
    op.create_index("ix_rdi_correction_run_id", "rdi_correction", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_rdi_correction_run_id", table_name="rdi_correction")
    op.drop_table("rdi_correction")
    op.drop_column("rdi_run", "predictions")
    op.drop_column("rdi_run", "review")
```

- [ ] **Step 5: Riga «Migrazioni»** — in `CLAUDE.md` e in `AGENTS.md` sostituire
  `testa \`c9d0e1f2a3b4\` (RDI: \`a7e8f9a0b1c2\` giri, \`b8f9a0b1c2d3\` golden, \`c9d0e1f2a3b4\` configurazione AI)`
  con
  `testa \`d0e1f2a3b4c5\` (RDI: \`a7e8f9a0b1c2\` giri, \`b8f9a0b1c2d3\` golden, \`c9d0e1f2a3b4\` configurazione AI, \`d0e1f2a3b4c5\` revisione dei casi incerti)`.

- [ ] **Step 6: Eseguire, deve passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_store.py tests/test_rdi_product.py`
Expected: PASS.

- [ ] **Step 7 (se il Postgres usa-e-getta sulla porta 5545 è acceso): migrazione su Postgres**

Run: `cd backend && TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5545/postgres ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_store.py`
Expected: PASS. (Se il container non c'è, la verifica `alembic upgrade head` su DB vergine la fa la CI.) Usare le credenziali del container di prova, mai il DB vero.

- [ ] **Step 8: Commit**

```bash
git add backend/app/models/rdi.py backend/app/models/__init__.py backend/alembic/versions/d0e1f2a3b4c5_rdi_review.py backend/tests/test_rdi_review_store.py CLAUDE.md AGENTS.md
git commit -m "feat(rdi): review e predictions sul giro, tabella rdi_correction (migrazione d0e1f2a3b4c5)"
```

---

## Task 3: `review.py` — casi incerti del sentiment e post simili del training [17]

**Files:**
- Create: `backend/app/reptech/core/rdi/review.py`
- Test: `backend/tests/test_rdi_review_core.py`

- [ ] **Step 1: Test che falliscono** — creare `backend/tests/test_rdi_review_core.py`:

```python
"""Casi incerti ed elementi per valutare (core, dati sintetici; nessuna chiamata di rete)."""
from __future__ import annotations

import json

import numpy as np
import pytest

from app.reptech.core.rdi import review as RV
from app.reptech.core.rdi import runner as R
from app.reptech.core.rdi.taxonomy import parse_taxonomy

P = RV.ReviewParams(margin=0.15, band=0.10, tm_sim=0.30)
CLASSES = ["positivo", "negativo", "neutro"]
TAX = parse_taxonomy([
    {"nome": "Mutui", "parent_is_a": None, "propagazione": False},
    {"nome": "Surroga", "parent_is_a": "Mutui", "propagazione": True},
    {"nome": "Carte", "parent_is_a": None, "propagazione": False},
])


def test_sentiment_margin_and_disagreement():
    ids, texts = ["a", "b", "c", "d"], ["t a", "t b", "t c", "t d"]
    proba = np.array([[0.90, 0.05, 0.05],    # sicuro e d'accordo
                      [0.45, 0.40, 0.15],    # margine 0,05 → incerto
                      [0.80, 0.10, 0.10],    # sicuro ma l'LLM dice negativo → disaccordo
                      [0.50, 0.40, 0.10]])   # margine 0,10 → incerto
    local = ["positivo"] * 4
    llm = ["positivo", "positivo", "negativo", None]
    final = ["positivo", "positivo", "negativo", "positivo"]
    seen: list[int] = []

    def neighbors(q):
        seen.extend(q)
        return {i: [{"text": "simile", "label": "neutro", "similarity": 0.9}] for i in q}
    res = RV.sentiment_cases(ids, texts, final, CLASSES, proba, local, llm, neighbors, P)
    assert res["found"] == 3 and "margine" in res["criterion"]
    assert [c["post_id"] for c in res["cases"]] == ["b", "d", "c"]            # incertezza decrescente
    b = res["cases"][0]
    assert b["reasons"] == ["margine"] and b["uncertainty"] == pytest.approx(0.95) and b["model"] == "positivo"
    assert b["evidence"]["probabilities"] == {"positivo": 0.45, "negativo": 0.4, "neutro": 0.15}
    assert b["evidence"]["local"] == {"label": "positivo", "probability": 0.45}
    assert b["evidence"]["llm"] == {"label": "positivo"} and b["evidence"]["rationale"] is None
    c = res["cases"][2]
    assert c["disagreement"] is True and c["reasons"] == ["disaccordo"] and c["model"] == "negativo"
    assert sorted(seen) == [1, 2, 3] and b["evidence"]["similar"][0]["label"] == "neutro"
    assert res["cases"][1]["evidence"]["llm"] is None                         # l'LLM non ha risposto per «d»


def test_sentiment_without_probabilities_uses_disagreement_and_caps(monkeypatch):
    monkeypatch.setattr(RV, "MAX_CASES", 2)
    n = 5
    res = RV.sentiment_cases([str(i) for i in range(n)], ["x"] * n, ["neutro"] * n, CLASSES, None,
                             ["neutro"] * n, ["negativo"] * n, None, P)
    assert res["found"] == 5 and len(res["cases"]) == 2
    assert all(c["uncertainty"] == 1.0 and c["evidence"]["margin"] is None for c in res["cases"])


def test_nearest_train_by_cosine():
    sim = np.array([[0.1, 0.9, 0.5, 0.7]])
    out = RV.nearest_train([0], sim, ["a", "b", "c", "d"], ["l0", "l1", "l2", "l3"])
    assert [(x["text"], x["label"], x["similarity"]) for x in out[0]] == \
        [("b", "l1", 0.9), ("d", "l3", 0.7), ("c", "l2", 0.5)]


def test_similarity_without_embeddings_uses_tfidf():
    pytest.importorskip("sklearn")
    sim = RV.similarity(["mutuo surroga banca", "carta di credito"], ["surroga del mutuo"])
    assert sim.shape == (1, 2) and sim[0, 0] > sim[0, 1]


def test_empty_task_keeps_the_criterion():
    e = RV.empty("topic", P, error="boom")
    assert e["found"] == 0 and e["cases"] == [] and e["error"] == "boom" and "0.10" in e["criterion"]
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_core.py`
Expected: FAIL con `ImportError: cannot import name 'review'`.

- [ ] **Step 3: Implementazione minima** — creare `backend/app/reptech/core/rdi/review.py`:

```python
"""Casi incerti da rivedere dopo il giro ed elementi per valutarli (Classificazione testi, passo 3).

Funzioni pure chiamate dal runner a fine di ogni task con ciò che il runner ha già calcolato (probabilità
del miglior motore locale, risposte grezze dell'LLM, embedding): nulla si ricalcola. Le strutture
restituite sono JSON e si salvano in `rdi_run.review`. numpy/scikit-learn si importano solo quando servono.

Forma di un task: {"criterion": str, "found": int, "cases": [caso, ...]} con al più MAX_CASES casi, dal più
incerto. Forma di un caso: {"index", "post_id", "text", "model", "uncertainty" (0-1), "disagreement",
"reasons", "evidence"}.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

TASKS = ("sentiment", "topic", "topic_modeling")
TASK_LABEL = {"sentiment": "Task 1 — sentiment", "topic": "Task 2 — topic analysis",
              "topic_modeling": "Task 3 — topic modeling"}
MAX_CASES = 200
N_SIMILAR = 3
TEXT_CHARS = 1500
SNIPPET_CHARS = 300

Neighbors = Callable[[list[int]], dict[int, list[dict]]]


@dataclass
class ReviewParams:
    margin: float = 0.15
    band: float = 0.10
    tm_sim: float = 0.30


def _r(x) -> float:
    return round(float(x), 4)


def criterion(task: str, p: ReviewParams) -> str:
    if task == "sentiment":
        return (f"margine fra le due classi più probabili sotto {p.margin:.2f}, oppure motore locale e LLM "
                "in disaccordo")
    if task == "topic":
        return (f"almeno un topic con probabilità entro ±{p.band:.2f} dalla propria soglia, disaccordo fra motore "
                "locale e LLM su almeno un topic, oppure post senza topic")
    return f"post outlier (-1) o con similarità al centro del proprio topic sotto {p.tm_sim:.2f}"


def empty(task: str, p: ReviewParams, error: str | None = None) -> dict:
    out: dict = {"criterion": criterion(task, p), "found": 0, "cases": []}
    if error:
        out["error"] = error
    return out


def _finish(task: str, p: ReviewParams, cases: list[dict]) -> dict:
    cases.sort(key=lambda c: (-c["uncertainty"], not c["disagreement"], c["index"]))
    return {"criterion": criterion(task, p), "found": len(cases), "cases": cases[:MAX_CASES]}


def _attach_similar(cases: list[dict], neighbors: Neighbors | None) -> None:
    if not cases or neighbors is None:
        return
    near = neighbors([c["index"] for c in cases])
    for c in cases:
        c["evidence"]["similar"] = near.get(c["index"], [])


def similarity(train_texts, query_texts, emb_tr=None, emb_q=None):
    """(n_query, n_train): coseno sugli embedding se ci sono, altrimenti TF-IDF di caratteri (come l'LLM)."""
    from app.reptech.core.rdi.llm import similarity as _sim
    return _sim(train_texts, query_texts, emb_tr, emb_q)


def nearest_train(query_idx: Sequence[int], sim, train_texts: Sequence[str], train_labels: Sequence,
                  k: int = N_SIMILAR) -> dict[int, list[dict]]:
    """I k post del training più simili a ciascun post del test indicato, con la loro etichetta."""
    import numpy as np
    out: dict[int, list[dict]] = {}
    for q in query_idx:
        row = np.asarray(sim[q])
        out[q] = [{"text": str(train_texts[j])[:SNIPPET_CHARS], "label": train_labels[j], "similarity": _r(row[j])}
                  for j in np.argsort(-row)[:k]]
    return out


# --- Task 1 -----------------------------------------------------------------------------------

def sentiment_cases(ids: Sequence[str], texts: Sequence[str], final: Sequence[str], classes: Sequence[str],
                    proba, local_pred: Sequence[str] | None, llm_pred: Sequence | None,
                    neighbors: Neighbors | None, p: ReviewParams) -> dict:
    """`proba` (n, k) e `local_pred` del miglior motore locale; `llm_pred` le risposte grezze dell'LLM
    (None = LLM non usato, elemento None = nessuna risposta valida per quel post)."""
    cases: list[dict] = []
    for i, pid in enumerate(ids):
        probs = {c: _r(v) for c, v in zip(classes, proba[i])} if proba is not None else {}
        top = sorted(probs.values(), reverse=True)
        margin = top[0] - top[1] if len(top) >= 2 else None
        loc = local_pred[i] if local_pred is not None else None
        llm = llm_pred[i] if llm_pred is not None else None
        disagree = loc is not None and llm is not None and loc != llm
        close = margin is not None and margin < p.margin
        if not (close or disagree):
            continue
        cases.append({
            "index": i, "post_id": pid, "text": str(texts[i])[:TEXT_CHARS], "model": final[i],
            "uncertainty": _r(1 - margin) if margin is not None else 1.0, "disagreement": disagree,
            "reasons": (["margine"] if close else []) + (["disaccordo"] if disagree else []),
            "evidence": {"probabilities": probs, "margin": _r(margin) if margin is not None else None,
                         "local": {"label": loc, "probability": probs.get(loc)} if loc is not None else None,
                         "llm": {"label": llm} if llm is not None else None,
                         "rationale": None, "similar": []}})
    res = _finish("sentiment", p, cases)
    _attach_similar(res["cases"], neighbors)
    return res
```

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_core.py`
Expected: PASS (5 test).

- [ ] **Step 5: Commit**

```bash
git add backend/app/reptech/core/rdi/review.py backend/tests/test_rdi_review_core.py
git commit -m "feat(rdi): casi incerti del sentiment con i post simili del training"
```

---

## Task 4: `review.py` — casi incerti dei topic [17]

**Files:**
- Modify: `backend/app/reptech/core/rdi/review.py`
- Test: `backend/tests/test_rdi_review_core.py`

- [ ] **Step 1: Test che fallisce** — in fondo a `backend/tests/test_rdi_review_core.py`:

```python
def test_topic_band_disagreement_and_empty():
    labels, thr = ["Mutui", "Surroga", "Carte"], [0.5, 0.5, 0.5]
    proba = np.array([[0.95, 0.90, 0.02],    # lontano dalle soglie e d'accordo → non incerto
                      [0.10, 0.05, 0.45],    # Carte a 0,05 dalla soglia → incerto (ed è senza topic)
                      [0.95, 0.90, 0.01],    # l'LLM aggiunge Carte → disaccordo
                      [0.20, 0.10, 0.05]])   # nessun topic → incerto
    local = [["Mutui", "Surroga"], [], ["Mutui", "Surroga"], []]
    llm = [["Mutui", "Surroga"], [], ["Mutui", "Surroga", "Carte"], []]
    final = [["Mutui", "Surroga"], [], ["Mutui", "Surroga", "Carte"], []]
    res = RV.topic_cases(["a", "b", "c", "d"], ["ta", "tb", "tc", "td"], final, labels, thr, proba, local, llm,
                         TAX, None, P)
    assert [c["post_id"] for c in res["cases"]] == ["b", "d", "c"]
    b = res["cases"][0]
    assert b["reasons"] == ["vicino alla soglia", "senza topic"] and b["uncertainty"] == pytest.approx(0.95)
    assert b["evidence"]["candidates"] == [{"topic": "Carte", "probability": 0.45, "threshold": 0.5}]
    c = res["cases"][2]
    assert c["disagreement"] is True and c["evidence"]["llm_topics"] == ["Mutui", "Surroga", "Carte"]
    assert c["evidence"]["inherited"] == ["Mutui"]                         # Surroga porta Mutui (parent_is_a)
    assert [x["topic"] for x in c["evidence"]["candidates"]] == ["Mutui", "Surroga", "Carte"]
    assert res["cases"][1]["reasons"] == ["senza topic"]
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_core.py -k topic_band`
Expected: FAIL con `AttributeError: module ... has no attribute 'topic_cases'`.

- [ ] **Step 3: Implementazione** — in fondo a `review.py`:

```python
# --- Task 2 -----------------------------------------------------------------------------------

def topic_cases(ids: Sequence[str], texts: Sequence[str], final: Sequence[Sequence[str]], labels: Sequence[str],
                thresholds: Sequence[float], proba, local_pred: Sequence | None, llm_pred: Sequence | None, tax,
                neighbors: Neighbors | None, p: ReviewParams) -> dict:
    """`labels`/`thresholds`/`proba` del miglior motore locale (soglia per topic); `final` i topic consegnati."""
    cases: list[dict] = []
    for i, pid in enumerate(ids):
        rows = ([(lab, float(v), float(t)) for lab, v, t in zip(labels, proba[i], thresholds)]
                if proba is not None and len(labels) else [])
        gap = min((abs(v - t) for _, v, t in rows), default=None)
        near = gap is not None and gap <= p.band
        loc = list(local_pred[i]) if local_pred is not None else None
        # l'LLM può omettere i genitori obbligatori: si chiude come i topic consegnati prima di confrontare
        llm = tax.close(llm_pred[i]) if llm_pred is not None and llm_pred[i] is not None else None
        disagree = loc is not None and llm is not None and set(loc) != set(llm)
        no_topic = not final[i]
        if not (near or disagree or no_topic):
            continue
        chosen = set(final[i]) | set(llm or [])
        cands = sorted((r for r in rows if r[1] >= r[2] - p.band or r[0] in chosen), key=lambda r: -r[1])[:8]
        listed = {r[0] for r in cands}
        cands += [(lab, None, None) for lab in final[i] if lab not in listed]   # es. scelti solo dall'LLM
        inherited: list[str] = []
        for lab in final[i]:
            for anc in tax.required_ancestors(lab):
                if anc in final[i] and anc not in inherited:
                    inherited.append(anc)
        cases.append({
            "index": i, "post_id": pid, "text": str(texts[i])[:TEXT_CHARS], "model": list(final[i]),
            "uncertainty": _r(max(0.0, 1.0 - gap)) if gap is not None else 1.0, "disagreement": disagree,
            "reasons": (["vicino alla soglia"] if near else []) + (["disaccordo"] if disagree else [])
                       + (["senza topic"] if no_topic else []),
            "evidence": {"candidates": [{"topic": lab, "probability": _r(v) if v is not None else None,
                                         "threshold": _r(t) if t is not None else None} for lab, v, t in cands],
                         "llm_topics": llm, "inherited": inherited, "rationale": None, "similar": []}})
    res = _finish("topic", p, cases)
    _attach_similar(res["cases"], neighbors)
    return res
```

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_core.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/reptech/core/rdi/review.py backend/tests/test_rdi_review_core.py
git commit -m "feat(rdi): casi incerti dei topic (banda di soglia, disaccordo, senza topic)"
```

---

## Task 5: `review.py` — casi incerti del topic modeling [17]

**Files:**
- Modify: `backend/app/reptech/core/rdi/review.py`
- Test: `backend/tests/test_rdi_review_core.py`

- [ ] **Step 1: Test che falliscono** — in fondo a `backend/tests/test_rdi_review_core.py`:

```python
def test_topic_modeling_outliers_weak_members_and_neighbours():
    V = np.array([[1, 0, 0], [1, 0, 0], [0, 1, 0], [0, 1, 0], [0, 0, 1], [0, 0.6, 0.8]], dtype="float32")
    assign = [0, 0, 1, 1, 0, -1]
    words = {0: ["mutuo", "tasso"], 1: ["carta", "frode"]}
    names = {0: "Mutui e tassi", 1: "Carte e frodi"}
    ids = [str(i) for i in range(6)]
    res = RV.tm_cases(ids, [f"post {i}" for i in ids], assign, words, names, V, RV.ReviewParams(tm_sim=0.5))
    assert [c["post_id"] for c in res["cases"]] == ["5", "4"]
    out, weak = res["cases"]
    assert out["model"] == -1 and out["reasons"] == ["outlier"] and out["uncertainty"] == 1.0
    assert out["evidence"]["topic"]["id"] == -1
    assert [t["id"] for t in out["evidence"]["nearest"]] == [1, 0]
    assert out["evidence"]["nearest"][0]["similarity"] == pytest.approx(0.6, abs=1e-3)
    assert [r["post_id"] for r in out["evidence"]["representatives"]] == ["2", "3"]
    assert weak["model"] == 0 and weak["reasons"] == ["appartenenza debole"]
    assert weak["evidence"]["topic"] == {"id": 0, "name": "Mutui e tassi", "keywords": ["mutuo", "tasso"],
                                         "similarity": pytest.approx(0.4472, abs=1e-3)}
    assert [r["post_id"] for r in weak["evidence"]["representatives"]] == ["0", "1"]


def test_doc_vectors_normalized_with_or_without_embeddings():
    v = RV.doc_vectors(["a b", "c d"], np.array([[3.0, 4.0], [0.0, 2.0]]))
    assert np.allclose(v, [[0.6, 0.8], [0.0, 1.0]])
    pytest.importorskip("sklearn")
    t = RV.doc_vectors(["surroga mutuo", "carta credito"], None)
    assert np.allclose(np.linalg.norm(t, axis=1), 1.0)
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_core.py -k "topic_modeling or doc_vectors"`
Expected: FAIL con `AttributeError: ... 'tm_cases'`.

- [ ] **Step 3: Implementazione** — in fondo a `review.py`:

```python
# --- Task 3 -----------------------------------------------------------------------------------

def doc_vectors(texts: Sequence[str], emb=None):
    """Vettori normalizzati dei post: gli embedding del giro se ci sono, altrimenti TF-IDF di caratteri."""
    import numpy as np
    if emb is not None:
        m = np.asarray(emb, dtype="float32")
    else:
        from sklearn.feature_extraction.text import TfidfVectorizer
        m = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True).fit_transform(
            list(texts)).toarray().astype("float32")
    return m / np.clip(np.linalg.norm(m, axis=1, keepdims=True), 1e-12, None)


def tm_cases(ids: Sequence[str], texts: Sequence[str], assignments: Sequence[int], words: dict[int, list[str]],
             names: dict[int, str], vectors, p: ReviewParams) -> dict:
    """Outlier e post con similarità al centroide del proprio topic sotto `p.tm_sim` (si usa la similarità e
    non la probabilità di BERTopic, che il giro non calcola per non rallentare)."""
    import numpy as np
    V = np.asarray(vectors, dtype="float32")
    topics = sorted(words)
    pos = {t: k for k, t in enumerate(topics)}
    members = {t: [i for i, a in enumerate(assignments) if int(a) == t] for t in topics}
    if topics:
        C = np.stack([V[members[t]].mean(0) if members[t] else np.zeros(V.shape[1], dtype="float32")
                      for t in topics])
        C = C / np.clip(np.linalg.norm(C, axis=1, keepdims=True), 1e-12, None)
        S = V @ C.T
    else:
        S = np.zeros((len(ids), 0), dtype="float32")

    def ref(t: int, i: int) -> dict:
        return {"id": int(t), "name": names.get(t, ""), "keywords": list(words.get(t, [])),
                "similarity": _r(S[i, pos[t]]) if t in pos else None}

    cases: list[dict] = []
    for i, pid in enumerate(ids):
        a = int(assignments[i])
        own = float(S[i, pos[a]]) if a in pos else None
        if a != -1 and own is not None and own >= p.tm_sim:
            continue
        order = [topics[k] for k in np.argsort(-S[i], kind="stable")] if topics else []
        proposed = a if a in pos else (order[0] if order else None)
        reps = []
        if proposed is not None:
            best = sorted((j for j in members[proposed] if j != i), key=lambda j: -S[j, pos[proposed]])[:N_SIMILAR]
            reps = [{"post_id": ids[j], "text": str(texts[j])[:SNIPPET_CHARS]} for j in best]
        cases.append({
            "index": i, "post_id": pid, "text": str(texts[i])[:TEXT_CHARS], "model": a,
            "uncertainty": 1.0 if own is None else _r(1 - own), "disagreement": False,
            "reasons": ["outlier"] if a == -1 else ["appartenenza debole"],
            "evidence": {"topic": ref(a, i) if a != -1 else {"id": -1, "name": "outlier", "keywords": [],
                                                              "similarity": None},
                         "nearest": [ref(t, i) for t in order if t != a][:2], "representatives": reps}})
    return _finish("topic_modeling", p, cases)
```

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_core.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/reptech/core/rdi/review.py backend/tests/test_rdi_review_core.py
git commit -m "feat(rdi): casi incerti del topic modeling (outlier, appartenenza debole, topic vicini)"
```

---

## Task 6: Runner — risposte grezze dell'LLM, `review` e `predictions` [17]

**Files:**
- Modify: `backend/app/reptech/core/rdi/llm.py` (campi `raw_test`, `seconds`; `_call`; `compete_sentiment`; `compete_topics`)
- Modify: `backend/app/reptech/core/rdi/runner.py` (`RunReport`, `run`)
- Test: `backend/tests/test_rdi_review_core.py`

- [ ] **Step 1: Test che falliscono** — in fondo a `backend/tests/test_rdi_review_core.py`:

```python
class EchoLLM:
    """Modello finto: sentiment e topic per parole chiave, motivazioni brevi (con ritardo a scelta)."""

    def __init__(self, delay: float = 0.0):
        self.systems: list[str] = []
        self.delay = delay

    def __call__(self, messages):
        import time
        system, user = messages[0]["content"], messages[1]["content"]
        self.systems.append(system)
        if '"motivazione"' in system:
            time.sleep(self.delay)
            return json.dumps([{"i": it["i"], "motivazione": f"caso dubbio {it['i']}"} for it in json.loads(user)])
        if "denominazione descrittiva" in system:
            return json.dumps({k: f"Tema {k}" for k in json.loads(user)})
        posts = json.loads(user.split("POST DA CLASSIFICARE:\n")[1])
        out = []
        for p in posts:
            t = p["testo"].lower()
            if "TASSONOMIA" in system:
                out.append({"i": p["i"], "topics": (["Surroga"] if "surroga" in t else []) + (["Carte"] if "carta" in t else [])})
            else:
                out.append({"i": p["i"], "sentiment": "negativo" if "disastr" in t else "positivo" if "ottim" in t else "neutro"})
        return json.dumps(out)


def _kit() -> R.Inputs:
    rows = ['"id";"testo";"sentiment";"topic"']
    for i in range(60):
        k = i % 3
        t = [f"la surroga del mutuo è un disastro {i}", f"la carta funziona ottimamente {i}", f"oggi piove a Roma {i}"][k]
        rows.append(f'"{i}";"{t}";"{["negativo", "positivo", "neutro"][k]}";"{["Mutui|Surroga", "Carte", ""][k]}"')
    tests = ["surroga del mutuo disastrosa", "carta ottima", "traffico in città", "mutuo e carta, bene e male"]
    test = ['"id";"testo"'] + [f'"t{i}";"{tests[i % 4]} {i}"' for i in range(40)]
    tax = json.dumps([{"nome": n.name, "parent_is_a": n.parent, "propagazione": n.propagate} for n in TAX.nodes]).encode()
    return R.Inputs("\n".join(rows).encode(), "train.csv", "\n".join(test).encode(), "test.csv", tax)


def test_runner_saves_review_and_full_predictions(tmp_path):
    pytest.importorskip("sklearn")
    live: dict = {}
    rep = R.run(_kit(), tmp_path, R.RunConfig(embedding_model=None, sentiment_engine="local", topic_engine="local",
                                              llm_topic_names=False, tm_sizes=(5,)), live=live)
    assert set(rep.review["tasks"]) == {"sentiment", "topic", "topic_modeling"}
    assert rep.review["params"] == {"margin": 0.15, "band": 0.10, "tm_sim": 0.30}
    assert rep.review["rationale"]["status"] == "off"
    p = rep.predictions
    assert len(p["ids"]) == len(p["sentiment"]) == len(p["topic"]) == len(p["tm_assign"]) == 40
    assert p["ids"][0] == "t0" and all(isinstance(t, list) for t in p["topic"]) and p["llm_info"] is None
    assert set(live["incerti"]) == {"sentiment", "topic", "topic_modeling"}
    for task in rep.review["tasks"].values():
        for c in task["cases"]:
            assert p["ids"][c["index"]] == c["post_id"]
    report = json.loads((tmp_path / "report.json").read_text("utf-8"))
    assert "review" not in report and "predictions" not in report
    json.dumps(rep.review)
    json.dumps(rep.predictions)                       # tutto serializzabile: va in colonne JSON


def test_runner_with_llm_keeps_llm_verdicts(tmp_path):
    pytest.importorskip("sklearn")
    from app.reptech.core.rdi.llm import LLMEngine
    eng = LLMEngine("fake/m", EchoLLM(), batch_size=10, concurrency=2)
    rep = R.run(_kit(), tmp_path, R.RunConfig(embedding_model=None, llm_topic_names=False, tm_sizes=(5,),
                                              review_rationale_timeout=0), llm=eng)
    assert len(eng.raw_test["sentiment"]) == 40 and len(eng.raw_test["topic"]) == 40
    assert eng.seconds >= 0 and eng.calls > 0
    for c in rep.review["tasks"]["sentiment"]["cases"]:
        assert c["evidence"]["llm"] is None or c["evidence"]["llm"]["label"] in ("positivo", "negativo", "neutro")
    assert rep.predictions["llm_info"]["modello"] == "fake/m"
    assert rep.review["rationale"]["status"] == "off"
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_core.py -k runner`
Expected: FAIL con `TypeError: run() got an unexpected keyword argument 'live'`.

- [ ] **Step 3: LLMEngine** — in `backend/app/reptech/core/rdi/llm.py`:
  - aggiungere `import time` fra gli import della libreria standard;
  - in `class LLMEngine`, dopo `disabled_reason: str | None = None`:
    ```python
    raw_test: dict = field(default_factory=dict)       # risposte grezze sul test per task (None = nessuna risposta)
    seconds: float = 0.0                               # tempo totale delle chiamate (per il tempo medio)
    ```
  - sostituire il corpo di `_call` con:
    ```python
        if self.disabled_reason:
            raise LLMUnavailable(self.disabled_reason)
        with self._lock:
            self.calls += 1
        t0 = time.perf_counter()
        try:
            out = self.complete([{"role": "system", "content": system}, {"role": "user", "content": user}])
        except Exception as exc:
            with self._lock:
                self.seconds += time.perf_counter() - t0
                self.errors += 1
                self._consecutive += 1
                if self._consecutive >= self.max_consecutive_errors and not self.disabled_reason:
                    self.disabled_reason = (f"{self._consecutive} chiamate di fila non riuscite, l'ultima con: "
                                            f"{type(exc).__name__}: {str(exc)[:200]}")
            raise
        with self._lock:
            self.seconds += time.perf_counter() - t0
            self._consecutive = 0
        return out
    ```
  - in `compete_sentiment`, subito dopo la riga `tst = self.predict_sentiment(...)` (prima di `_check_coverage`): `self.raw_test["sentiment"] = list(tst)`;
  - in `compete_topics`, subito dopo `tst = self.predict_topics(...)`: `self.raw_test["topic"] = [list(t) if t is not None else None for t in tst]`.

- [ ] **Step 4: RunReport** — in `runner.py`, in `class RunReport` dopo `log: list = field(default_factory=list)`:

```python
    review: dict | None = None        # casi incerti (rdi_run.review): fuori da report.json
    predictions: dict | None = None   # output completi del modello (rdi_run.predictions): fuori da report.json
```

- [ ] **Step 5: run()** — in `runner.py`:
  - firma e docstring:
    ```python
    def run(inputs: Inputs, out_dir: str | Path, config: RunConfig | None = None, *,
            progress: Progress | None = None, embedder=None, llm=None, live: dict | None = None) -> RunReport:
        """`embedder`/`llm` iniettabili (test); altrimenti costruiti dalla configurazione. `live`, se dato, riceve i
        conteggi provvisori dei casi incerti (`live["incerti"][task]`) per l'avanzamento dal vivo."""
        from app.reptech.core.rdi import review as RV
    ```
  - subito dopo la funzione interna `_sub(idx)` (prima di «# --- 3. sentiment»):
    ```python
    params = RV.ReviewParams(margin=cfg.review_margin, band=cfg.review_band, tm_sim=cfg.review_tm_sim)
    review_tasks: dict = {t: RV.empty(t, params) for t in RV.TASKS}

    def _review(task: str, frac: float, build) -> None:
        """I casi incerti non devono mai far perdere il giro: un errore qui lascia il task senza casi."""
        try:
            review_tasks[task] = build()
        except Exception as exc:                       # noqa: BLE001
            review_tasks[task] = RV.empty(task, params, error=f"{type(exc).__name__}: {str(exc)[:200]}")
        n = review_tasks[task]["found"]
        if live is not None:
            live.setdefault("incerti", {})[task] = n
        step(f"{RV.TASK_LABEL[task]}: {n} casi incerti segnati per la revisione", frac)
    ```
  - nel blocco del sentiment, dentro il `try`, subito dopo l'assegnazione `rep.tasks["sentiment"] = {...}`:
    ```python
        lab_texts, lab_labels = [t for t, _ in lab], [s for _, s in lab]
        e_tr, e_te = _sub(idx)
        llm_raw = (getattr(llm, "raw_test", None) or {}).get("sentiment") if cfg.sentiment_engine != "local" else None
        base = res.best
        _review("sentiment", 0.37, lambda: RV.sentiment_cases(
            ids, test_texts, sent_pred, base.extra.get("classes", []), base.test_proba, base.test_pred, llm_raw,
            lambda q: RV.nearest_train(q, RV.similarity(lab_texts, test_texts, e_tr, e_te), lab_texts, lab_labels),
            params))
    ```
  - nel blocco dei topic, dentro il `try`, subito dopo `rep.tasks["topic_analysis"] = {...}`:
    ```python
        tr_texts = [train.records[i].text for i in idx]
        tr_topics = [list(train.records[i].topics or []) for i in idx]
        e_tr, e_te = _sub(idx)
        llm_raw = (getattr(llm, "raw_test", None) or {}).get("topic") if cfg.topic_engine != "local" else None
        base = res.best
        _review("topic", 0.57, lambda: RV.topic_cases(
            ids, test_texts, topic_pred, base.extra.get("labels", []), base.extra.get("thresholds", []),
            base.test_proba, base.test_pred, llm_raw, tax,
            lambda q: RV.nearest_train(q, RV.similarity(tr_texts, test_texts, e_tr, e_te), tr_texts, tr_topics),
            params))
    ```
  - prima di «# --- 5. topic modeling» aggiungere `tm_assign, tm_topics = [-1] * len(ids), []`; nel `try` del topic modeling, subito dopo `rep.tasks["topic_modeling"] = {...}`:
    ```python
        tm_assign = [int(a) for a in tm.assignments]
        tm_topics = [[int(t), n, list(w)] for t, n, w in tm.rows()]
        _review("topic_modeling", 0.88, lambda: RV.tm_cases(ids, test_texts, tm.assignments, tm.words, tm.names,
                                                             RV.doc_vectors(test_texts, emb_cache.get("test")),
                                                             params))
    ```
  - prima di «# --- 6. validazione §7»:
    ```python
    rationale = {"status": "off", "requested": 0, "received": 0}
    rep.review = {"version": 1, "params": asdict(params), "tasks": review_tasks, "rationale": rationale}
    rep.predictions = {"ids": list(ids), "sentiment": list(sent_pred), "topic": [list(t) for t in topic_pred],
                       "tm_assign": tm_assign, "tm_topics": tm_topics, "llm_info": getattr(llm, "info", None)}
    ```
  - sostituire la riga che scrive `REPORT_FILE` con:
    ```python
    dump = {k: v for k, v in asdict(rep).items() if k not in ("review", "predictions")}
    (out / REPORT_FILE).write_text(json.dumps(dump, ensure_ascii=False, indent=2, default=str), "utf-8")
    ```

- [ ] **Step 6: Eseguire, deve passare; poi le suite del motore**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_core.py tests/test_rdi_llm.py tests/test_rdi_local.py tests/test_rdi_cli.py tests/test_rdi_core.py`
Expected: PASS (tutti).

- [ ] **Step 7: Commit**

```bash
git add backend/app/reptech/core/rdi/llm.py backend/app/reptech/core/rdi/runner.py backend/tests/test_rdi_review_core.py
git commit -m "feat(rdi): il runner calcola i casi incerti e conserva gli output completi del modello"
```

---

## Task 7: Passata delle motivazioni dell'LLM [dopo]

Senza questo task i casi hanno `rationale: null` e l'interfaccia mostra «Motivazione dell'LLM non disponibile»; tutto il resto funziona.

**Files:**
- Modify: `backend/app/reptech/core/rdi/llm.py` (`RATIONALE_SYSTEM`, `_short`, `LLMEngine.rationales`)
- Modify: `backend/app/reptech/core/rdi/review.py` (`add_rationales`)
- Modify: `backend/app/reptech/core/rdi/runner.py` (chiamata a fine giro)
- Test: `backend/tests/test_rdi_review_core.py`

- [ ] **Step 1: Test che falliscono** — in fondo a `backend/tests/test_rdi_review_core.py`:

```python
def _task(n: int) -> dict:
    return {"criterion": "x", "found": n, "cases": [
        {"index": i, "post_id": f"p{i}", "text": f"testo {i}", "model": "neutro", "uncertainty": 0.9,
         "disagreement": False, "reasons": ["margine"], "evidence": {"rationale": None}} for i in range(n)]}


def test_rationales_fill_cases_and_report_status():
    from app.reptech.core.rdi.llm import LLMEngine
    eng = LLMEngine("fake/m", EchoLLM(), batch_size=10, concurrency=2)
    tasks = {"sentiment": _task(3), "topic": _task(2), "topic_modeling": _task(4)}
    st = RV.add_rationales(tasks, eng, timeout=10)
    assert st == {"status": "ok", "requested": 5, "received": 5}
    assert tasks["sentiment"]["cases"][1]["evidence"]["rationale"] == "caso dubbio 1"
    assert all("rationale" not in c["evidence"] or c["evidence"]["rationale"] is None
               for c in tasks["topic_modeling"]["cases"])             # il task 3 non ha motivazioni
    assert any('"motivazione"' in s for s in eng.complete.systems)


def test_rationales_timeout_is_partial_and_never_raises():
    from app.reptech.core.rdi.llm import LLMEngine
    eng = LLMEngine("fake/m", EchoLLM(delay=1.0), batch_size=1, concurrency=1)
    tasks = {"sentiment": _task(4), "topic": _task(0), "topic_modeling": _task(0)}
    st = RV.add_rationales(tasks, eng, timeout=0.3)
    assert st["status"] in ("partial", "failed") and st["requested"] == 4 and st["received"] < 4
    assert RV.add_rationales(tasks, None, timeout=10)["status"] == "off"


def test_short_caps_words():
    from app.reptech.core.rdi.llm import _short
    assert _short(" ".join(["parola"] * 50)).count("parola") == 30
    assert _short(None) is None and _short("  ") is None
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_core.py -k "rationale or short"`
Expected: FAIL con `AttributeError: ... 'add_rationales'`.

- [ ] **Step 3: LLM** — in `backend/app/reptech/core/rdi/llm.py`:
  - in testa, fra gli import: `from concurrent.futures import ThreadPoolExecutor, wait`;
  - dopo le altre costanti dei prompt:
    ```python
    RATIONALE_SYSTEM = (
        "Sei un analista di una banca. Per ogni post ricevi il testo e l'esito proposto dal modello "
        "(sentiment o topic). Spiega in al più 30 parole, in italiano, perché il caso è dubbio o perché "
        "l'esito è plausibile. Rispondi solo con un array JSON di oggetti {\"i\": <numero>, \"motivazione\": <testo>}."
    )


    def _short(text, words: int = 30) -> str | None:
        if not isinstance(text, str) or not text.strip():
            return None
        return " ".join(text.split()[:words])
    ```
  - in `class LLMEngine`, dopo `name_topics`:
    ```python
    def rationales(self, items: list[dict], timeout: float) -> dict[int, str]:
        """`items` = [{"i": chiave, "testo": ..., "esito": ...}]. Motivazioni brevi; ciò che non arriva entro
        `timeout` secondi si abbandona (le chiamate in corso finiscono da sole, i lotti in coda si annullano)."""
        if not items or self.disabled_reason:
            return {}
        out: dict[int, str] = {}
        batches = [items[k:k + self.batch_size] for k in range(0, len(items), self.batch_size)]

        def one(batch: list[dict]) -> dict[int, str]:
            # numerazione 1..n dentro il lotto, come gli altri prompt; poi si torna alle chiavi del chiamante
            msg = [{"i": k, "testo": it["testo"], "esito": it["esito"]} for k, it in enumerate(batch, 1)]
            raw = self._call(RATIONALE_SYSTEM, json.dumps(msg, ensure_ascii=False))
            vals = self._parse_by_i(raw, len(batch), "motivazione", _short) or []
            return {it["i"]: v for it, v in zip(batch, vals) if v}

        pool = ThreadPoolExecutor(max_workers=max(1, self.concurrency))
        futures = [pool.submit(one, b) for b in batches]
        done, _ = wait(futures, timeout=timeout)
        pool.shutdown(wait=False, cancel_futures=True)
        for f in done:
            if f.exception() is None:
                out.update(f.result())
        return out
    ```
    (`_parse_by_i(out, n, key, conv)` legge le chiavi `i` da 1 a `n` e restituisce la lista dei valori convertiti, oppure `None` se il lotto è incompleto: in quel caso il lotto non porta motivazioni.)

- [ ] **Step 4: review.py** — in fondo:

```python
# --- motivazioni dell'LLM (task 1 e 2) --------------------------------------------------------

def add_rationales(tasks: dict, llm, timeout: float) -> dict:
    """Riempie `evidence.rationale` dei casi di sentiment e topic. Non solleva mai: lo stato dice com'è andata."""
    cases = [c for t in ("sentiment", "topic") for c in tasks.get(t, {}).get("cases", [])]
    if llm is None or not cases or timeout <= 0:
        return {"status": "off", "requested": len(cases) if llm is not None else 0, "received": 0}
    items = [{"i": k, "testo": c["text"][:800],
              "esito": c["model"] if isinstance(c["model"], str) else ", ".join(c["model"]) or "nessun topic"}
             for k, c in enumerate(cases)]
    try:
        got = llm.rationales(items, timeout)
    except Exception:                                  # noqa: BLE001
        got = {}
    for k, c in enumerate(cases):
        if k in got:
            c["evidence"]["rationale"] = got[k]
    n = len(got)
    return {"status": "ok" if n == len(cases) else "partial" if n else "failed",
            "requested": len(cases), "received": n}
```

- [ ] **Step 5: Runner** — in `runner.py`, sostituire la riga `rationale = {"status": "off", "requested": 0, "received": 0}` (Task 6) con:

```python
    rationale = {"status": "off", "requested": 0, "received": 0}
    if llm and cfg.review_rationale_timeout > 0:
        step("Motivazioni dell'LLM per i casi incerti", 0.90)
        rationale = RV.add_rationales(review_tasks, llm, cfg.review_rationale_timeout)
        step(f"Motivazioni ricevute: {rationale['received']} su {rationale['requested']}", 0.92)
```

- [ ] **Step 6: Eseguire, deve passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_core.py tests/test_rdi_llm.py`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add backend/app/reptech/core/rdi/llm.py backend/app/reptech/core/rdi/review.py backend/app/reptech/core/rdi/runner.py backend/tests/test_rdi_review_core.py
git commit -m "feat(rdi): motivazioni brevi dell'LLM per i casi incerti, con tempo massimo"
```

---

## Task 8: Worker — salvataggio di `review`/`predictions`, avanzamento dal vivo [17]

**Files:**
- Modify: `backend/app/reptech/rdi_jobs.py` (`process`, `_llm_stats`)
- Modify: `backend/app/api/rdi.py` (`_BLOBS`, `_run_out`)
- Test: `backend/tests/test_rdi_product.py`

- [ ] **Step 1: Adeguare i runner finti** — in `backend/tests/test_rdi_product.py` le due funzioni interne `def runner(inputs, out, cfg, progress, embedder, llm):` (in `test_cancel_while_running` e in `test_llm_that_cannot_be_built_is_reported_in_the_run_log`) diventano `def runner(inputs, out, cfg, progress, embedder, llm, live=None):`.

- [ ] **Step 2: Test che fallisce** — in fondo a `backend/tests/test_rdi_product.py`:

```python
def test_process_saves_review_predictions_and_live_progress(db, db_engine, db_org_id):
    from types import SimpleNamespace
    run = J.create_run(db, db_org_id, files={"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")},
                       overrides=None, label=None, user=None)
    S = sessionmaker(bind=db_engine)
    J.claim_next(db)
    llm = SimpleNamespace(calls=4, errors=1, seconds=2.0, info={"modello": "fake"})

    def runner(inputs, out, cfg, progress, embedder, llm, live=None):
        live.setdefault("incerti", {})["sentiment"] = 7
        progress("Task 1 — sentiment: 7 casi incerti segnati per la revisione", 0.37)
        with S() as s:
            p = s.get(RdiRun, run.id).progress
        assert p["incerti"] == {"sentiment": 7}
        assert p["llm"] == {"chiamate": 4, "errori": 1, "secondi_medi": 0.5}
        (Path(out) / "x.txt").write_text("ok")
        return SimpleNamespace(
            ok=True, seconds=1.0, tasks={}, validation=[], data={}, taxonomy={},
            review={"version": 1, "tasks": {"sentiment": {"criterion": "c", "found": 7, "cases": [{}] * 7},
                                            "topic": {"criterion": "c", "found": 0, "cases": []},
                                            "topic_modeling": {"criterion": "c", "found": 2, "cases": [{}, {}]}}},
            predictions={"ids": ["1"]})
    assert J.process(S, run.id, runner=runner, llm=llm) == "done"
    db.refresh(run)
    assert run.review["version"] == 1 and run.predictions == {"ids": ["1"]}
    assert run.summary["revisione"] == {"sentiment": 7, "topic": 0, "topic_modeling": 2}
    assert run.progress["incerti"] == {"sentiment": 7} and run.progress["llm"]["chiamate"] == 4


def test_run_detail_exposes_live_progress(client, db):
    rid = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(LOCAL_ONLY)}).json()["id"]
    r = db.get(RdiRun, rid)
    r.progress = {"stage": "x", "frac": 0.3, "log": [], "incerti": {"sentiment": 3},
                  "llm": {"chiamate": 2, "errori": 0, "secondi_medi": 1.2}}
    db.commit()
    d = client.get(f"/rdi/runs/{rid}").json()
    assert d["live"] == {"incerti": {"sentiment": 3}, "llm": {"chiamate": 2, "errori": 0, "secondi_medi": 1.2}}
    assert "review" not in d and "predictions" not in d
```

e in testa al file aggiungere `from pathlib import Path`.

- [ ] **Step 3: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_product.py -k "live or review_predictions"`
Expected: FAIL (`KeyError: 'incerti'` / `KeyError: 'live'`).

- [ ] **Step 4: process()** — in `backend/app/reptech/rdi_jobs.py`:
  - sopra `def process`:
    ```python
    def _llm_stats(llm) -> dict | None:
        """Chiamate, errori e tempo medio dell'LLM fin qui (per l'avanzamento dal vivo)."""
        if not llm or not hasattr(llm, "calls"):
            return None
        calls = int(getattr(llm, "calls", 0) or 0)
        secs = float(getattr(llm, "seconds", 0.0) or 0.0)
        return {"chiamate": calls, "errori": int(getattr(llm, "errors", 0) or 0),
                "secondi_medi": round(secs / calls, 2) if calls else None}
    ```
  - in `process`, accanto a `log` e `last`: `live: dict = {}`;
  - nella funzione `progress`, sostituire l'assegnazione di `r.progress` con:
    ```python
            r.progress = {"stage": msg, "frac": round(frac, 3), "log": log[-200:],
                          "incerti": dict(live.get("incerti", {})), "llm": _llm_stats(llm)}
    ```
  - la chiamata del runner diventa:
    ```python
            rep = runner(inputs, tmp, run_config(cfg_values), progress=progress, embedder=embedder, llm=llm,
                         live=live)
    ```
  - dopo `summary = _summary(rep)`:
    ```python
            review, predictions = getattr(rep, "review", None), getattr(rep, "predictions", None)
            if review:
                summary["revisione"] = {t: len(v.get("cases", [])) for t, v in review.get("tasks", {}).items()}
    ```
  - prima del `try`: `status, summary, blob, error = "failed", None, None, None` diventa `status, summary, blob, error, review, predictions = "failed", None, None, None, None, None`;
  - scrittura finale:
    ```python
        r.status, r.summary, r.result_zip, r.error, r.finished_at = status, summary, blob, error, _now()
        r.review, r.predictions = review, predictions
        r.progress = {"stage": {"done": "completato", "cancelled": "annullato"}.get(status, "fallito"),
                      "frac": 1.0, "log": log[-200:], "incerti": dict(live.get("incerti", {})),
                      "llm": _llm_stats(llm)}
    ```

- [ ] **Step 5: API** — in `backend/app/api/rdi.py`:
  ```python
  _BLOBS = (defer(RdiRun.train_data), defer(RdiRun.test_data), defer(RdiRun.taxonomy_data), defer(RdiRun.result_zip),
            defer(RdiRun.golden_data), defer(RdiRun.review), defer(RdiRun.predictions))
  ```
  e in `_run_out`, dentro `if detail:`:
  ```python
        p = r.progress or {}
        out["live"] = {"incerti": p.get("incerti") or {}, "llm": p.get("llm")}
  ```

- [ ] **Step 6: Eseguire, deve passare; poi il file intero**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_product.py`
Expected: PASS (compreso `test_worker_runs_end_to_end_and_results_download`, che ora salva anche `review`).

- [ ] **Step 7: Commit**

```bash
git add backend/app/reptech/rdi_jobs.py backend/app/api/rdi.py backend/tests/test_rdi_product.py
git commit -m "feat(rdi): il worker salva casi incerti e output del modello; avanzamento LLM e incerti dal vivo"
```

---

## Task 9: `rdi_review.py` — validazione e applicazione delle correzioni (puro) [17]

**Files:**
- Create: `backend/app/reptech/rdi_review.py`
- Test: `backend/tests/test_rdi_review_store.py`

- [ ] **Step 1: Test che falliscono** — in fondo a `backend/tests/test_rdi_review_store.py`:

```python
from app.reptech import rdi_review as RR
from app.reptech.core.rdi.taxonomy import load_taxonomy
from tests.test_rdi_product import TAX

PRED = {"ids": ["1", "2", "3"], "sentiment": ["positivo", "neutro", "negativo"],
        "topic": [["Carte"], [], ["Mutui", "Surroga"]], "tm_assign": [0, -1, 1],
        "tm_topics": [[0, "Carte e frodi", ["carta", "frode"]], [1, "Mutui", ["mutuo"]]], "llm_info": None}


def test_normalize_value_per_task():
    tax = load_taxonomy(TAX)
    assert RR.normalize_value("sentiment", "Negativo", tax=tax, tm_ids={0, 1}) == "negativo"
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("sentiment", 3, tax=tax, tm_ids={0, 1})
    assert RR.normalize_value("topic", ["surroga"], tax=tax, tm_ids=set()) == ["Mutui", "Surroga"]   # genitore aggiunto
    assert RR.normalize_value("topic", [], tax=tax, tm_ids=set()) == []
    with pytest.raises(RR.ReviewError, match="tassonomia"):
        RR.normalize_value("topic", ["Inesistente"], tax=tax, tm_ids=set())
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("topic", "Carte", tax=tax, tm_ids=set())
    assert RR.normalize_value("topic_modeling", -1, tax=tax, tm_ids={0, 1}) == -1
    assert RR.normalize_value("topic_modeling", 1, tax=tax, tm_ids={0, 1}) == 1
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("topic_modeling", 7, tax=tax, tm_ids={0, 1})
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("topic_modeling", True, tax=tax, tm_ids={0, 1})


def test_more_than_five_topics_is_rejected():
    tax = load_taxonomy(json.dumps([{"nome": f"T{i}", "parent_is_a": None, "propagazione": False}
                                    for i in range(7)]).encode())
    with pytest.raises(RR.ReviewError, match="5"):
        RR.normalize_value("topic", [f"T{i}" for i in range(6)], tax=tax, tm_ids=set())


def test_model_value_apply_and_format():
    assert RR.model_value(PRED, "topic", 2) == ["Mutui", "Surroga"]
    assert RR.model_value(PRED, "topic_modeling", 1) == -1
    sent, top, tm = RR.apply_corrections(PRED, {("sentiment", "2"): "negativo", ("topic", "2"): ["Carte"],
                                                ("topic_modeling", "2"): 0, ("sentiment", "zzz"): "neutro"})
    assert sent == ["positivo", "negativo", "negativo"] and top[1] == ["Carte"] and tm == [0, 0, 1]
    assert PRED["sentiment"][1] == "neutro"                          # gli output del modello non cambiano
    names = {"0": "Carte e frodi"}
    assert RR.fmt_value("topic", [], names) == "nessun topic"
    assert RR.fmt_value("topic", ["Mutui", "Surroga"], names) == "Mutui | Surroga"
    assert RR.fmt_value("topic_modeling", -1, names) == "-1 · outlier"
    assert RR.fmt_value("topic_modeling", 0, names) == "0 · Carte e frodi"
    assert RR.fmt_value("sentiment", "neutro", names) == "neutro"
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_store.py -k "normalize or five or apply"`
Expected: FAIL con `ImportError: cannot import name 'rdi_review'`.

- [ ] **Step 3: Implementazione** — creare `backend/app/reptech/rdi_review.py`:

```python
"""Revisione umana dei casi incerti (Classificazione testi, passi 3 e 4).

Le decisioni stanno in `rdi_correction` e non toccano mai gli output del modello (`rdi_run.predictions`):
CSV, controlli §7, metodologia e zip della versione «con correzioni» si rigenerano al volo applicandole;
la versione «solo modello» rigenera gli stessi file senza decisioni. I giri eseguiti prima di questa
funzione (senza `review`) restano scaricabili così com'erano.
"""
from __future__ import annotations

import io
import json
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import RdiCorrection, RdiRun
from app.reptech.core.rdi.dataset import SENTIMENT_LABELS, normalize_sentiment
from app.reptech.core.rdi.taxonomy import MAX_LABELS, Taxonomy, load_taxonomy

TASKS = ("sentiment", "topic", "topic_modeling")
TASK_LABEL = {"sentiment": "Task 1 — sentiment", "topic": "Task 2 — topic analysis",
              "topic_modeling": "Task 3 — topic modeling"}
VERSIONS = ("corrected", "model")
SENTIMENT_ORDER = ("negativo", "neutro", "positivo")      # tasti 1 / 2 / 3
OLD_RUN = ("Questo giro è stato eseguito prima della revisione dei casi incerti: rilancialo per poter rivedere "
           "i casi e scegliere la versione da consegnare.")


class ReviewError(ValueError):
    """Valore o richiesta non validi (422)."""
    status = 422


class ReviewConflict(ReviewError):
    """Lo stato del giro non lo consente (409)."""
    status = 409


def has_review(run: RdiRun) -> bool:
    return bool(run.review) and bool(run.predictions)


def model_value(pred: dict, task: str, idx: int):
    if task == "sentiment":
        return pred["sentiment"][idx]
    if task == "topic":
        return list(pred["topic"][idx])
    return int(pred["tm_assign"][idx])


def normalize_value(task: str, value, *, tax: Taxonomy | None, tm_ids: set[int]):
    """Valore della decisione in forma canonica, o ReviewError con il motivo leggibile."""
    if task == "sentiment":
        v = normalize_sentiment(value) if isinstance(value, str) else None
        if v not in SENTIMENT_LABELS:
            raise ReviewError("Sentiment non valido: usa positivo, negativo o neutro")
        return v
    if task == "topic":
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            raise ReviewError("Topic: attesa una lista di nomi della tassonomia")
        names: list[str] = []
        for x in value:
            n = tax.resolve(x)
            if n is None:
                raise ReviewError(f"Topic «{x}» non presente nella tassonomia")
            if n not in names:
                names.append(n)
        if len(names) > MAX_LABELS:
            raise ReviewError(f"Al più {MAX_LABELS} topic per post")
        closed = tax.close(names)
        if len(closed) > MAX_LABELS:
            extra = ", ".join(n for n in closed if n not in names)
            raise ReviewError(f"Con i topic padre obbligatori ({extra}) si superano i {MAX_LABELS} topic per post")
        return closed
    if task == "topic_modeling":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ReviewError("Topic modeling: atteso l'id di un topic oppure -1 (outlier)")
        if value != -1 and value not in tm_ids:
            raise ReviewError(f"Topic {value} non presente fra quelli trovati nel giro")
        return int(value)
    raise ReviewError(f"Task sconosciuto: {task}")


def apply_corrections(pred: dict, decisions: dict[tuple[str, str], object]) -> tuple[list, list, list]:
    """Copie degli output con le decisioni applicate; i post che non esistono si ignorano."""
    pos = {pid: i for i, pid in enumerate(pred["ids"])}
    sent = list(pred["sentiment"])
    top = [list(t) for t in pred["topic"]]
    tm = [int(a) for a in pred["tm_assign"]]
    target = {"sentiment": sent, "topic": top, "topic_modeling": tm}
    for (task, pid), v in decisions.items():
        i = pos.get(pid)
        if i is not None and task in target:
            target[task][i] = list(v) if task == "topic" else v
    return sent, top, tm


def fmt_value(task: str, v, names: dict[str, str]) -> str:
    """Valore leggibile (registro, metodologia). `names` = id del topic (stringa) → nome."""
    if task == "topic":
        return " | ".join(v) if v else "nessun topic"
    if task == "topic_modeling":
        return "-1 · outlier" if int(v) == -1 else f"{int(v)} · {names.get(str(int(v)), '')}".rstrip(" ·")
    return str(v)
```

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_store.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/reptech/rdi_review.py backend/tests/test_rdi_review_store.py
git commit -m "feat(rdi): validazione e applicazione delle correzioni della revisione"
```

---

## Task 10: `rdi_review.py` — decisioni nel DB, casi da rivedere, registro [17]

**Files:**
- Modify: `backend/app/reptech/rdi_review.py`
- Test: `backend/tests/test_rdi_review_store.py`

- [ ] **Step 1: Test che falliscono** — in fondo a `backend/tests/test_rdi_review_store.py`:

```python
def _case(i: int, pid: str, model, task: str) -> dict:
    return {"index": i, "post_id": pid, "text": f"testo {pid}", "model": model, "uncertainty": 0.9,
            "disagreement": False, "reasons": ["margine"], "evidence": {}}


def _reviewed_run(db, org_id):
    """Giro «done» con revisione finta (niente modelli: veloce)."""
    run = J.create_run(db, org_id, files={"train": ("a", b"x"), "test": ("b", b"y"),
                                          "taxonomy": ("tassonomia.json", TAX)},
                       overrides=None, label="prova", user=None)
    run.status = "done"
    run.predictions = dict(PRED)
    run.review = {"version": 1, "params": {}, "rationale": {"status": "off"}, "tasks": {
        "sentiment": {"criterion": "c1", "found": 2, "cases": [_case(1, "2", "neutro", "sentiment"),
                                                               _case(0, "1", "positivo", "sentiment")]},
        "topic": {"criterion": "c2", "found": 1, "cases": [_case(1, "2", [], "topic")]},
        "topic_modeling": {"criterion": "c3", "found": 1, "cases": [_case(1, "2", -1, "topic_modeling")]}}}
    db.commit()
    return run


def test_save_confirm_replace_and_delete(db, db_org_id):
    run = _reviewed_run(db, db_org_id)
    c = RR.save_decision(db, run, "sentiment", "2", "negativo", " troppo dubbio ", "a@b.it")
    assert c.value == "negativo" and c.confirmed_model is False and c.note == "troppo dubbio"
    c = RR.save_decision(db, run, "sentiment", "2", "neutro", None, "a@b.it")      # sostituisce
    assert c.confirmed_model is True and db.query(RdiCorrection).count() == 1
    RR.save_decision(db, run, "topic", "2", ["Surroga"], None, None)
    assert db.query(RdiCorrection).filter_by(task="topic").one().value == ["Mutui", "Surroga"]
    assert RR.counts(db, run) == {"sentiment": {"cases": 2, "reviewed": 1, "corrected": 0},
                                  "topic": {"cases": 1, "reviewed": 1, "corrected": 1},
                                  "topic_modeling": {"cases": 1, "reviewed": 0, "corrected": 0}}
    assert RR.delete_decision(db, run, "topic", "2") is True
    assert RR.delete_decision(db, run, "topic", "2") is False


def test_save_rejects_unknown_post_old_and_running_runs(db, db_org_id):
    run = _reviewed_run(db, db_org_id)
    with pytest.raises(RR.ReviewError, match="non presente"):
        RR.save_decision(db, run, "sentiment", "999", "neutro", None, None)
    with pytest.raises(RR.ReviewError):
        RR.save_decision(db, run, "boh", "1", "neutro", None, None)
    run.status = "running"
    with pytest.raises(RR.ReviewConflict):
        RR.save_decision(db, run, "sentiment", "1", "neutro", None, None)
    run.status, run.review = "done", None
    with pytest.raises(RR.ReviewConflict, match="rilancialo"):
        RR.save_decision(db, run, "sentiment", "1", "neutro", None, None)


def test_review_payload_options_and_corrections_log(db, db_org_id):
    run = _reviewed_run(db, db_org_id)
    RR.save_decision(db, run, "sentiment", "2", "negativo", "ironico", "a@b.it")
    RR.save_decision(db, run, "sentiment", "1", "positivo", None, "a@b.it")          # conferma
    RR.save_decision(db, run, "topic_modeling", "2", 1, None, "a@b.it")
    p = RR.review_payload(db, run, "sentiment")
    assert p["available"] is True and p["criterion"] == "c1" and p["found"] == 2
    assert [c["post_id"] for c in p["cases"]] == ["2", "1"]
    assert p["cases"][0]["decision"]["value"] == "negativo" and p["cases"][0]["decision"]["note"] == "ironico"
    assert p["cases"][1]["decision"]["confirmed_model"] is True
    assert [o["value"] for o in p["options"]] == ["negativo", "neutro", "positivo"]
    assert p["counts"]["sentiment"]["reviewed"] == 2
    tm = RR.review_payload(db, run, "topic_modeling")["options"]
    assert [o["value"] for o in tm] == [0, 1, -1] and tm[0]["label"] == "0 · Carte e frodi"
    tp = RR.review_payload(db, run, "topic")["options"]
    assert {"value": "Surroga", "label": "Surroga", "parent": "Mutui", "propagate": True} in tp
    log = RR.corrections_log(db, run)
    assert [(r["task"], r["post_id"]) for r in log] == [("sentiment", "2"), ("topic_modeling", "2")]
    assert log[0]["model_label"] == "neutro" and log[0]["value_label"] == "negativo"
    assert log[0]["text"] == "testo 2" and log[1]["value_label"] == "1 · Mutui"
    run.review = None
    old = RR.review_payload(db, run, "sentiment")
    assert old["available"] is False and "rilancialo" in old["message"] and old["cases"] == []
```

e in testa al file `from app.models import RdiCorrection` è già presente (Task 2).

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_store.py -k "save or payload"`
Expected: FAIL con `AttributeError: module 'app.reptech.rdi_review' has no attribute 'save_decision'`.

- [ ] **Step 3: Implementazione** — in fondo a `backend/app/reptech/rdi_review.py`:

```python
# --- decisioni ----------------------------------------------------------------------------------

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _tm_names(pred: dict) -> dict[str, str]:
    return {str(int(t[0])): t[1] for t in pred.get("tm_topics", [])}


def _check_open(run: RdiRun, task: str) -> int | None:
    if not has_review(run):
        raise ReviewConflict(OLD_RUN)
    if run.status != "done":
        raise ReviewConflict("La revisione è possibile solo su un giro completato")
    if task not in TASKS:
        raise ReviewError(f"Task sconosciuto: {task}")
    return None


def save_decision(db: Session, run: RdiRun, task: str, post_id: str, value, note: str | None,
                  user: str | None) -> RdiCorrection:
    """Salva (o sostituisce) la decisione su un post del test. «Confermato» lo stabilisce il server:
    valore normalizzato uguale all'output del modello."""
    _check_open(run, task)
    pred = run.predictions
    try:
        idx = pred["ids"].index(post_id)
    except ValueError:
        raise ReviewError(f"Post «{post_id}» non presente nel file di test") from None
    tax = load_taxonomy(run.taxonomy_data) if task == "topic" else None
    v = normalize_value(task, value, tax=tax, tm_ids={int(t[0]) for t in pred.get("tm_topics", [])})
    model = model_value(pred, task, idx)
    confirmed = (set(v) == set(model)) if task == "topic" else v == model
    clean_note = (note or "").strip()[:1000] or None
    for _ in range(2):                                 # due persone sullo stesso caso: vince l'ultima
        row = db.query(RdiCorrection).filter_by(run_id=run.id, task=task, post_id=post_id).first()
        if row is None:
            row = RdiCorrection(run_id=run.id, task=task, post_id=post_id)
            db.add(row)
        row.value, row.confirmed_model, row.note, row.user, row.created_at = v, confirmed, clean_note, user, _now()
        try:
            db.commit()
            return row
        except IntegrityError:
            db.rollback()
    raise ReviewConflict("Decisione salvata nello stesso momento da un'altra persona: riprova")


def delete_decision(db: Session, run: RdiRun, task: str, post_id: str) -> bool:
    _check_open(run, task)
    n = db.query(RdiCorrection).filter_by(run_id=run.id, task=task, post_id=post_id).delete()
    db.commit()
    return bool(n)


def _rows(db: Session, run: RdiRun) -> list[RdiCorrection]:
    return (db.query(RdiCorrection).filter(RdiCorrection.run_id == run.id)
            .order_by(RdiCorrection.created_at, RdiCorrection.id).all())


def counts(db: Session, run: RdiRun) -> dict:
    tasks = (run.review or {}).get("tasks", {})
    out = {t: {"cases": len(tasks.get(t, {}).get("cases", [])), "reviewed": 0, "corrected": 0} for t in TASKS}
    for r in _rows(db, run):
        if r.task in out:
            out[r.task]["reviewed"] += 1
            out[r.task]["corrected"] += 0 if r.confirmed_model else 1
    return out


def options(run: RdiRun, task: str) -> list[dict]:
    if task == "sentiment":
        return [{"value": s, "label": s} for s in SENTIMENT_ORDER]
    if task == "topic":
        tax = load_taxonomy(run.taxonomy_data)
        return [{"value": n.name, "label": n.name, "parent": n.parent, "propagate": bool(n.propagate)}
                for n in tax.nodes]
    pred = run.predictions or {}
    names = _tm_names(pred)
    return ([{"value": int(t[0]), "label": fmt_value("topic_modeling", int(t[0]), names)}
             for t in pred.get("tm_topics", [])] + [{"value": -1, "label": "-1 · outlier"}])


def _decision_out(r: RdiCorrection | None) -> dict | None:
    if r is None:
        return None
    return {"value": r.value, "confirmed_model": r.confirmed_model, "note": r.note, "user": r.user,
            "created_at": r.created_at.isoformat() if r.created_at else None}


def review_payload(db: Session, run: RdiRun, task: str) -> dict:
    """Casi incerti di un task con la decisione già presa (se c'è), opzioni e contatori."""
    if task not in TASKS:
        raise ReviewError(f"Task sconosciuto: {task}")
    base = {"task": task, "label": TASK_LABEL[task]}
    if not has_review(run):
        return {**base, "available": False, "message": OLD_RUN, "criterion": "", "found": 0, "cases": [],
                "options": [], "counts": counts(db, run), "rationale": None}
    t = run.review["tasks"].get(task, {"criterion": "", "found": 0, "cases": []})
    by_post = {r.post_id: r for r in _rows(db, run) if r.task == task}
    return {**base, "available": True, "message": t.get("error"), "criterion": t["criterion"], "found": t["found"],
            "cases": [{**c, "decision": _decision_out(by_post.get(c["post_id"]))} for c in t["cases"]],
            "options": options(run, task), "counts": counts(db, run),
            "rationale": run.review.get("rationale")}


def corrections_log(db: Session, run: RdiRun) -> list[dict]:
    """Solo le correzioni vere (le conferme contano come «rivisti» ma non sono correzioni)."""
    if not has_review(run):
        return []
    pred = run.predictions
    pos = {pid: i for i, pid in enumerate(pred["ids"])}
    names = _tm_names(pred)
    texts = {(t, c["post_id"]): c["text"] for t, v in run.review["tasks"].items() for c in v.get("cases", [])}
    out = []
    for r in _rows(db, run):
        if r.confirmed_model or r.post_id not in pos:
            continue
        model = model_value(pred, r.task, pos[r.post_id])
        out.append({"task": r.task, "task_label": TASK_LABEL[r.task], "post_id": r.post_id,
                    "text": texts.get((r.task, r.post_id), ""), "model": model, "value": r.value,
                    "model_label": fmt_value(r.task, model, names), "value_label": fmt_value(r.task, r.value, names),
                    "note": r.note, "user": r.user,
                    "created_at": r.created_at.isoformat() if r.created_at else None})
    return out
```

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_store.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/reptech/rdi_review.py backend/tests/test_rdi_review_store.py
git commit -m "feat(rdi): decisioni della revisione nel DB, casi da rivedere e registro delle correzioni"
```

---

## Task 11: Metodologia — sezione «Revisione umana» [17]

**Files:**
- Modify: `backend/app/reptech/core/rdi/methodology.py`
- Test: `backend/tests/test_rdi_review_store.py`

- [ ] **Step 1: Test che falliscono** — in fondo a `backend/tests/test_rdi_review_store.py`:

```python
RV_DOC = {"version": "corrected",
          "tasks": {"sentiment": {"label": "Task 1 — sentiment", "criterion": "margine sotto 0.15", "found": 12,
                                  "reviewed": 5, "corrected": 2},
                    "topic": {"label": "Task 2 — topic analysis", "criterion": "banda", "found": 3, "reviewed": 0,
                              "corrected": 0}},
          "rows": [{"task_label": "Task 1 — sentiment", "post_id": "p|1", "model_label": "neutro",
                    "value_label": "negativo", "note": "ironico", "user": "a@b.it", "created_at": "2026-12-17T10:00"}]}


def test_review_section_corrected_and_model():
    from app.reptech.core.rdi.methodology import review_section
    md = review_section(RV_DOC)
    assert md.startswith("## Revisione umana") and "con correzioni" in md
    assert "margine sotto 0.15" in md and "| 12 | 5 | 2 |" in md
    assert "p/1" in md and "ironico" in md                       # «|» non spezza la tabella
    assert "10 post fra i casi incerti non rivisti" in md and "rimasti come deciso dai modelli" in md
    model = review_section({**RV_DOC, "version": "model", "rows": []})
    assert "solo modello" in model and "Non ci sono correzioni" in model and "Registro" not in model


def test_render_puts_review_before_section_7():
    from app.reptech.core.rdi.methodology import render
    rep = {"tasks": {}, "config": {"embedding_model": None, "seed": 1}, "environment": {}, "started_at": 0,
           "seconds": 1, "validation": [], "inputs": {}, "log": [],
           "data": {"train": {"righe": 1, "colonne": "x", "sentiment": {}, "senza_topic": 0, "avvisi": []},
                    "test": {"righe": 1, "colonne": "x", "avvisi": []}},
           "taxonomy": {"topic": 1, "macro_topic": 1, "specificazioni": 0, "con_propagazione": 0, "avvisi": []}}
    md = render(rep, review=RV_DOC)
    assert md.index("## Revisione umana") < md.index("## Controlli preliminari (§7)")
    assert "## Revisione umana" not in render(rep)
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_store.py -k "review_section or before_section"`
Expected: FAIL con `ImportError: cannot import name 'review_section'`.

- [ ] **Step 3: Implementazione** — in `backend/app/reptech/core/rdi/methodology.py`, prima di `def render`:

```python
def review_section(rv: dict) -> str:
    """Sezione «Revisione umana». `rv` = {"version": "corrected"|"model", "tasks": {task: {label, criterion,
    found, reviewed, corrected}}, "rows": [correzioni]} (lo prepara app.reptech.rdi_review.review_doc)."""
    L: list[str] = []
    a = L.append
    a("## Revisione umana\n")
    if rv["version"] == "model":
        a("Versione consegnata: **solo modello**. I file sono gli output dei modelli senza interventi umani. "
          "Non ci sono correzioni; i casi incerti individuati sono riportati per trasparenza.\n")
    else:
        a("Versione consegnata: **con correzioni**. Dopo l'elaborazione una persona ha rivisto i casi che i "
          "modelli segnalavano come incerti, con gli elementi usati dai modelli (probabilità, soglie, verdetto "
          "dell'LLM, post simili del training). Le decisioni sono applicate ai file consegnati; gli output dei "
          "modelli restano conservati senza modifiche.\n")
    a(_table([{"task": t["label"], "criterio": t["criterion"], "casi incerti": t["found"],
               "rivisti": t["reviewed"], "corretti": t["corrected"]} for t in rv["tasks"].values()],
             ["task", "criterio", "casi incerti", "rivisti", "corretti"]))
    if rv["version"] == "model":
        a("Tutti i post sono rimasti come deciso dai modelli.\n")
        return "\n".join(L)
    a("### Registro delle correzioni\n")
    a(_table([{"task": r["task_label"], "id": r["post_id"], "modello": r["model_label"],
               "corretto": r["value_label"], "motivazione": r.get("note") or "", "chi": r.get("user") or "",
               "quando": r.get("created_at") or ""} for r in rv["rows"]],
             ["task", "id", "modello", "corretto", "motivazione", "chi", "quando"]))
    left = sum(max(0, t["found"] - t["reviewed"]) for t in rv["tasks"].values())
    a(f"Ci sono {left} post fra i casi incerti non rivisti: sono rimasti come deciso dai modelli, come tutti "
      "i post non segnalati.\n")
    return "\n".join(L)
```

  (`_table` scrive le righe come `| v1 | v2 |` e sostituisce «|» con «/» dentro le celle.)

  Poi in `render`:
  - firma: `def render(rep, llm_info: dict | None = None, review: dict | None = None) -> str:`
  - subito prima di `a("## Controlli preliminari (§7)\n")`:
    ```python
    if review:
        a(review_section(review))
    ```

- [ ] **Step 4: Eseguire, deve passare; poi la suite del motore**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_store.py tests/test_rdi_core.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/reptech/core/rdi/methodology.py backend/tests/test_rdi_review_store.py
git commit -m "feat(rdi): sezione «Revisione umana» nella documentazione metodologica"
```

---

## Task 12: `rdi_review.py` — consegna rigenerata (CSV, §7, metodologia, golden) [17]

**Files:**
- Modify: `backend/app/reptech/rdi_review.py`
- Test: `backend/tests/test_rdi_review_store.py`

- [ ] **Step 1: Test che falliscono** — in fondo a `backend/tests/test_rdi_review_store.py`:

```python
def _golden() -> bytes:
    rows = ['"id";"sentiment";"topic"']
    for i in range(30):
        rows.append(f'"t{i}";"{["negativo", "positivo", "neutro"][i % 3]}";"{["Mutui|Surroga", "Carte", ""][i % 3]}"')
    return ("\n".join(rows) + "\n").encode()


def _real_run(db, db_engine, org_id):
    """Giro vero con i motori locali (scikit-learn), soglie larghe per avere casi in tutti i task."""
    pytest.importorskip("sklearn")
    from sqlalchemy.orm import sessionmaker
    from tests.test_rdi_product import LOCAL_ONLY, _test, _train
    run = J.create_run(db, org_id, files={"train": ("train.csv", _train()), "test": ("test.csv", _test()),
                                          "taxonomy": ("tassonomia.json", TAX), "golden": ("golden.csv", _golden())},
                       overrides={**LOCAL_ONLY, "review_margin": 50, "review_band": 50, "review_tm_sim": 100},
                       label=None, user=None)
    J.claim_next(db)
    assert J.process(sessionmaker(bind=db_engine), run.id) == "done"
    db.refresh(run)
    return run


def test_delivery_model_is_byte_identical_and_corrected_applies_decisions(db, db_engine, db_org_id):
    from app.reptech.core.rdi import writer as W
    run = _real_run(db, db_engine, db_org_id)
    assert RR.has_review(run) and run.review["tasks"]["sentiment"]["found"] > 0
    original = RR.original_files(run)
    model = RR.build_delivery(db, run, "model")
    for name in (W.CLASSIFICATION_FILE, W.ASSIGNMENTS_FILE, W.TOPICS_FILE):
        assert model.files[name] == original[name], name
    assert all(v["ok"] for v in model.validation)
    md = model.files["metodologia.md"].decode()
    assert "## Revisione umana" in md and "solo modello" in md

    i0 = run.predictions["ids"].index("t0")
    new = "positivo" if run.predictions["sentiment"][i0] != "positivo" else "negativo"
    RR.save_decision(db, run, "sentiment", "t0", new, "verificato a mano", "a@b.it")
    RR.save_decision(db, run, "topic_modeling", "t1", -1, None, "a@b.it")
    corr = RR.build_delivery(db, run, "corrected")
    csv = corr.files[W.CLASSIFICATION_FILE].decode()
    assert f'"t0";"{new}";' in csv and csv != original[W.CLASSIFICATION_FILE].decode()
    assert '"t1";"-1"' in corr.files[W.ASSIGNMENTS_FILE].decode()
    assert all(v["ok"] for v in corr.validation), corr.validation
    md = corr.files["metodologia.md"].decode()
    assert "con correzioni" in md and "verificato a mano" in md and "t0" in md
    assert corr.files["metodologia.pdf"].startswith(b"%PDF")
    assert corr.golden is not None and "sentiment_punti" in corr.golden
    assert corr.files["report.json"] == original["report.json"]          # il report del modello non cambia
    assert RR.build_delivery(db, run, "model").files[W.CLASSIFICATION_FILE] == original[W.CLASSIFICATION_FILE]
    names = zipfile.ZipFile(io.BytesIO(RR.zip_files(corr.files))).namelist()
    assert names == sorted(corr.files)


def test_delivery_of_an_old_run_is_the_original_zip(db, db_engine, db_org_id):
    run = _real_run(db, db_engine, db_org_id)
    run.review = run.predictions = None
    db.commit()
    d = RR.build_delivery(db, run, "corrected")
    assert d.files == RR.original_files(run)
    assert d.validation and all("file" in v for v in d.validation)
    with pytest.raises(RR.ReviewError):
        RR.build_delivery(db, run, "boh")
```

e in testa al file: `import io` e `import zipfile`.

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_store.py -k delivery`
Expected: FAIL con `AttributeError: ... 'original_files'`.

- [ ] **Step 3: Implementazione** — in fondo a `backend/app/reptech/rdi_review.py`:

```python
# --- consegna -----------------------------------------------------------------------------------

@dataclass
class Delivery:
    files: dict[str, bytes]
    validation: list[dict] = field(default_factory=list)
    golden: dict | None = None


def original_files(run: RdiRun) -> dict[str, bytes]:
    if not run.result_zip:
        raise ReviewConflict("Risultati non ancora disponibili")
    with zipfile.ZipFile(io.BytesIO(run.result_zip)) as z:
        return {n: z.read(n) for n in z.namelist()}


def zip_files(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            z.writestr(name, files[name])
    return buf.getvalue()


def decisions(db: Session, run: RdiRun) -> dict[tuple[str, str], object]:
    return {(r.task, r.post_id): r.value for r in _rows(db, run)}


def review_doc(db: Session, run: RdiRun, version: str) -> dict:
    """Dati della sezione «Revisione umana» della metodologia."""
    tasks = run.review["tasks"]
    c = counts(db, run)
    return {"version": version,
            "tasks": {t: {"label": TASK_LABEL[t], "criterion": tasks.get(t, {}).get("criterion", ""),
                          "found": tasks.get(t, {}).get("found", 0),
                          "reviewed": c[t]["reviewed"] if version == "corrected" else 0,
                          "corrected": c[t]["corrected"] if version == "corrected" else 0} for t in TASKS},
            "rows": corrections_log(db, run) if version == "corrected" else []}


def _check_rows(checks) -> list[dict]:
    return [{"file": c.name, "ok": c.ok, "errori": c.errors, "avvisi": c.warnings, "stat": c.stats} for c in checks]


def build_delivery(db: Session, run: RdiRun, version: str) -> Delivery:
    """File della versione chiesta. I CSV si riscrivono con lo stesso writer del giro (la versione «solo
    modello» esce identica byte per byte), poi si rifanno i controlli §7, il golden e la metodologia."""
    from app.reptech import rdi_jobs as J
    from app.reptech.core.rdi import writer as W
    from app.reptech.core.rdi.methodology import render
    from app.reptech.core.rdi.runner import METHOD_FILE, METHOD_PDF, REPORT_FILE
    from app.reptech.core.rdi.validate import check_all

    if version not in VERSIONS:
        raise ReviewError("Versione non valida: corrected oppure model")
    files = original_files(run)
    if not has_review(run):                            # giro precedente alla revisione: com'era
        summary = run.summary or {}
        return Delivery(files, [{"file": v["file"], "ok": v["ok"], "errori": v.get("errori", []), "avvisi": [],
                                 "stat": {}} for v in summary.get("validazione", [])], summary.get("golden"))
    pred = run.predictions
    sent, top, tm = apply_corrections(pred, decisions(db, run) if version == "corrected" else {})
    tax = load_taxonomy(run.taxonomy_data)
    with tempfile.TemporaryDirectory(prefix="rdi_cons_") as tmp:
        out = Path(tmp)
        W.write_all(out,
                    classification=(W.classification_rows(pred["ids"], sent, top)
                                    if W.CLASSIFICATION_FILE in files else None),
                    assignments=list(zip(pred["ids"], tm)) if W.ASSIGNMENTS_FILE in files else None,
                    topics=[tuple(t) for t in pred["tm_topics"]] if W.TOPICS_FILE in files else None)
        validation = _check_rows(check_all(out, pred["ids"], tax))
        golden = (J._score_golden(out, (run.golden_name, run.golden_data), run.taxonomy_data)
                  if run.golden_data else None)
        for name in (W.CLASSIFICATION_FILE, W.ASSIGNMENTS_FILE, W.TOPICS_FILE):
            if (out / name).exists():
                files[name] = (out / name).read_bytes()
    report = json.loads(files[REPORT_FILE].decode("utf-8"))
    report["validation"] = validation                  # §7 della versione consegnata
    md = render(report, llm_info=pred.get("llm_info"), review=review_doc(db, run, version))
    files[METHOD_FILE] = md.encode("utf-8")
    try:
        from app.reptech.core.rdi.pdf import markdown_to_pdf
        files[METHOD_PDF] = markdown_to_pdf(md, title="Prova RDI - documentazione metodologica")
    except Exception:                                  # noqa: BLE001 — senza PDF resta il .md aggiornato
        files.pop(METHOD_PDF, None)
    return Delivery(files, validation, golden)
```

  Nota: se `check_all` segnala un errore anche sulla versione «solo modello», il problema era già nel giro (vedi `summary["validazione"]`): non va nascosto.

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_store.py`
Expected: PASS. Se il confronto byte per byte della versione «solo modello» fallisce, confrontare `pred["tm_topics"]`/`pred["topic"]` con quanto il runner passa a `W.write_all` e catturare in `predictions` esattamente quegli argomenti (Task 6, Step 5): l'identità è un requisito.

- [ ] **Step 5: Commit**

```bash
git add backend/app/reptech/rdi_review.py backend/tests/test_rdi_review_store.py
git commit -m "feat(rdi): consegna rigenerata con le correzioni (CSV, controlli §7, golden, metodologia)"
```

---

## Task 13: Router della revisione, audit `rdi.review`, eliminazione in cascata [17]

**Files:**
- Create: `backend/app/api/rdi_review.py`
- Modify: `backend/app/main.py`, `backend/app/security/audit.py`, `backend/app/api/rdi.py` (`delete_run`)
- Test: `backend/tests/test_rdi_review_api.py`

- [ ] **Step 1: Test che falliscono** — creare `backend/tests/test_rdi_review_api.py`:

```python
"""API della revisione e della consegna (Classificazione testi)."""
from __future__ import annotations

import base64
import io
import json
import zipfile

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import AuditEvent, RdiCorrection, RdiRun
from tests.test_rdi_product import LOCAL_ONLY, _files
from tests.test_rdi_review_store import PRED, _case

REVIEW = {"version": 1, "params": {}, "rationale": {"status": "off"}, "tasks": {
    "sentiment": {"criterion": "c1", "found": 1, "cases": [_case(1, "2", "neutro", "sentiment")]},
    "topic": {"criterion": "c2", "found": 0, "cases": []},
    "topic_modeling": {"criterion": "c3", "found": 1, "cases": [_case(1, "2", -1, "topic_modeling")]}}}


def _fake_done(client, db) -> int:
    rid = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(LOCAL_ONLY)}).json()["id"]
    r = db.get(RdiRun, rid)
    r.status, r.predictions, r.review = "done", dict(PRED), json.loads(json.dumps(REVIEW))
    db.commit()
    return rid


def test_review_get_put_delete_and_audit(client, db):
    rid = _fake_done(client, db)
    g = client.get(f"/rdi/runs/{rid}/review", params={"task": "sentiment"})
    assert g.status_code == 200 and g.json()["cases"][0]["post_id"] == "2" and g.json()["cases"][0]["decision"] is None
    assert client.get(f"/rdi/runs/{rid}/review", params={"task": "boh"}).status_code == 422
    p = client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "negativo", "note": "ironico"})
    assert p.status_code == 200, p.text
    assert p.json()["decision"]["confirmed_model"] is False and p.json()["counts"]["sentiment"]["corrected"] == 1
    ev = db.query(AuditEvent).filter_by(event="rdi.review").order_by(AuditEvent.id.desc()).first()
    assert ev.detail == {"run": rid, "task": "sentiment", "post": "2", "azione": "correzione"}
    c = client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "neutro"})
    assert c.json()["decision"]["confirmed_model"] is True
    assert client.put(f"/rdi/runs/{rid}/review/sentiment/999", json={"value": "neutro"}).status_code == 422
    assert client.put(f"/rdi/runs/{rid}/review/topic/2", json={"value": ["Nulla"]}).status_code == 422
    log = client.get(f"/rdi/runs/{rid}/corrections").json()
    assert log == []                                                  # una conferma non è una correzione
    assert client.delete(f"/rdi/runs/{rid}/review/sentiment/2").status_code == 204
    assert client.delete(f"/rdi/runs/{rid}/review/sentiment/2").status_code == 404
    ev = db.query(AuditEvent).filter_by(event="rdi.review").order_by(AuditEvent.id.desc()).first()
    assert ev.detail["azione"] == "ripristino"


def test_post_ids_with_slashes_and_old_runs(client, db):
    rid = _fake_done(client, db)
    r = db.get(RdiRun, rid)
    r.predictions = {**PRED, "ids": ["a/b", "2", "3"]}
    db.commit()
    assert client.put(f"/rdi/runs/{rid}/review/sentiment/a/b", json={"value": "neutro"}).status_code == 200
    r.review = None
    db.commit()
    assert client.get(f"/rdi/runs/{rid}/review", params={"task": "sentiment"}).json()["available"] is False
    old = client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "neutro"})
    assert old.status_code == 409 and "rilancialo" in old.json()["detail"]


def test_review_of_running_run_conflicts_and_other_org_is_404(client, db):
    rid = _fake_done(client, db)
    db.get(RdiRun, rid).status = "running"
    db.commit()
    assert client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "neutro"}).status_code == 409
    assert client.get("/rdi/runs/99999/review").status_code == 404


def test_delete_run_removes_its_corrections(client, db):
    rid = _fake_done(client, db)
    client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "negativo"})
    assert db.query(RdiCorrection).filter_by(run_id=rid).count() == 1
    assert client.delete(f"/rdi/runs/{rid}").status_code == 204
    db.expire_all()
    assert db.query(RdiCorrection).filter_by(run_id=rid).count() == 0
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_api.py`
Expected: FAIL (404 sulle rotte `/review`).

- [ ] **Step 3: Router** — creare `backend/app/api/rdi_review.py`:

```python
"""API della revisione dei casi incerti e della consegna (Classificazione testi, passi 3 e 4).

Stesso ruolo e stesse regole di `app/api/rdi.py`: Supervisor, tutto per organizzazione, risposte rapide
(la consegna si rigenera in memoria in pochi secondi anche su 3.000 post)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import AuthCtx
from app.api.rdi import SUPERVISOR, _get_run, _user
from app.db import get_db
from app.reptech import rdi_review as RR
from app.security import audit

router = APIRouter(prefix="/rdi/runs/{run_id}", tags=["rdi"])
TASK_RE = "^(sentiment|topic|topic_modeling)$"
VERSION_RE = "^(corrected|model)$"


def _http(exc: RR.ReviewError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


class DecisionIn(BaseModel):
    value: Any
    note: str | None = None


@router.get("/review")
def get_review(run_id: int, task: str = Query("sentiment", pattern=TASK_RE), db: Session = Depends(get_db),
               ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    return RR.review_payload(db, _get_run(db, ctx, run_id), task)


@router.put("/review/{task}/{post_id:path}")
def put_decision(run_id: int, task: str, post_id: str, body: DecisionIn, db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    run = _get_run(db, ctx, run_id)
    try:
        row = RR.save_decision(db, run, task, post_id, body.value, body.note, _user(ctx))
    except RR.ReviewError as exc:
        raise _http(exc) from None
    audit.record(db, "rdi.review", org_id=ctx.org_id, user=ctx.user,
                 detail={"run": run.id, "task": task, "post": post_id,
                         "azione": "conferma" if row.confirmed_model else "correzione"})
    return {"decision": RR._decision_out(row), "counts": RR.counts(db, run)}


@router.delete("/review/{task}/{post_id:path}", status_code=204)
def delete_decision(run_id: int, task: str, post_id: str, db: Session = Depends(get_db),
                    ctx: AuthCtx = Depends(SUPERVISOR)) -> Response:
    run = _get_run(db, ctx, run_id)
    try:
        found = RR.delete_decision(db, run, task, post_id)
    except RR.ReviewError as exc:
        raise _http(exc) from None
    if not found:
        raise HTTPException(status_code=404, detail="Nessuna decisione su questo caso")
    audit.record(db, "rdi.review", org_id=ctx.org_id, user=ctx.user,
                 detail={"run": run.id, "task": task, "post": post_id, "azione": "ripristino"})
    return Response(status_code=204)


@router.get("/corrections")
def corrections(run_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    return RR.corrections_log(db, _get_run(db, ctx, run_id))
```

  (La rotta `/delivery` arriva nel Task 14, insieme al download per versione.)

- [ ] **Step 4: Registrazione e audit**
  - `backend/app/main.py`: `from app.api import rdi_review as rdi_review_routes` accanto a `rdi_routes`, e `app.include_router(rdi_review_routes.router)` subito dopo `app.include_router(rdi_routes.router)`.
  - `backend/app/security/audit.py`, in `EVENT_LABEL` dopo `"config.ai_profile": "Profilo AI",`: `"rdi.review": "Revisione di un caso (Classificazione testi)",`.
  - `backend/app/api/rdi.py`, in `delete_run`, prima di `db.delete(run)` (SQLite nei test non applica `ON DELETE CASCADE`):
    ```python
    from app.models import RdiCorrection
    db.query(RdiCorrection).filter(RdiCorrection.run_id == run.id).delete()
    ```

- [ ] **Step 5: Eseguire, deve passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_api.py tests/test_rdi_product.py tests/test_security_audit.py`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/api/rdi_review.py backend/app/main.py backend/app/security/audit.py backend/app/api/rdi.py backend/tests/test_rdi_review_api.py
git commit -m "feat(rdi): API della revisione dei casi incerti con audit rdi.review"
```

---

## Task 14: Consegna e download per versione (`version=corrected|model`) [17]

**Files:**
- Modify: `backend/app/api/rdi_review.py` (rotta `/delivery`)
- Modify: `backend/app/api/rdi.py` (`download`, `list_files`)
- Test: `backend/tests/test_rdi_review_api.py`

- [ ] **Step 1: Test che falliscono** — in fondo a `backend/tests/test_rdi_review_api.py`:

```python
def _real_done(client, db_engine) -> int:
    pytest.importorskip("sklearn")
    from app.reptech.worker import run_rdi_once
    over = {**LOCAL_ONLY, "review_margin": 50}
    rid = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(over)}).json()["id"]
    assert run_rdi_once(sessionmaker(bind=db_engine)) is True
    assert client.get(f"/rdi/runs/{rid}").json()["status"] == "done"
    return rid


def test_delivery_and_download_by_version(client, db_engine):
    rid = _real_done(client, db_engine)
    case = client.get(f"/rdi/runs/{rid}/review", params={"task": "sentiment"}).json()["cases"][0]
    new = "positivo" if case["model"] != "positivo" else "negativo"
    assert client.put(f"/rdi/runs/{rid}/review/sentiment/{case['post_id']}", json={"value": new}).status_code == 200

    d = client.get(f"/rdi/runs/{rid}/delivery", params={"version": "corrected"}).json()
    assert d["version"] == "corrected" and d["available"] is True
    assert all(v["ok"] for v in d["validation"]) and d["counts"]["sentiment"]["corrected"] == 1
    assert isinstance(d["tm_names"], dict)
    assert client.get(f"/rdi/runs/{rid}/delivery", params={"version": "boh"}).status_code == 422

    corr = client.get(f"/rdi/runs/{rid}/download", params={"file": "predizioni_classificazione.csv"}).content
    model = client.get(f"/rdi/runs/{rid}/download",
                       params={"file": "predizioni_classificazione.csv", "version": "model"}).content
    assert f'"{case["post_id"]}";"{new}";'.encode() in corr and corr != model
    z = client.get(f"/rdi/runs/{rid}/download", params={"version": "model"})
    assert 'rdi_giro_' in z.headers["content-disposition"] and "_solo_modello.zip" in z.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
        assert zf.read("predizioni_classificazione.csv") == model
        assert "solo modello" in zf.read("metodologia.md").decode()
    zc = client.get(f"/rdi/runs/{rid}/download")                           # predefinita: con correzioni
    assert "_solo_modello" not in zc.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(zc.content)) as zf:
        assert zf.read("predizioni_classificazione.csv") == corr
    assert client.get(f"/rdi/runs/{rid}/download", params={"version": "x"}).status_code == 422
    assert client.get(f"/rdi/runs/{rid}/download", params={"file": "../x"}).status_code == 404
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_api.py -k by_version`
Expected: FAIL (404 su `/delivery`).

- [ ] **Step 3: Rotta `/delivery`** — in fondo a `backend/app/api/rdi_review.py`:

```python
@router.get("/delivery")
def delivery(run_id: int, version: str = Query("corrected", pattern=VERSION_RE), db: Session = Depends(get_db),
             ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Controlli §7, contatori, golden e nomi dei topic della versione scelta, prima di scaricare."""
    run = _get_run(db, ctx, run_id, blobs=True)
    try:
        d = RR.build_delivery(db, run, version)
    except RR.ReviewError as exc:
        raise _http(exc) from None
    return {"version": version, "available": RR.has_review(run), "message": None if RR.has_review(run) else RR.OLD_RUN,
            "validation": d.validation, "counts": RR.counts(db, run), "golden": d.golden,
            "tm_names": RR._tm_names(run.predictions or {}), "files": sorted(d.files)}
```

- [ ] **Step 4: Download** — in `backend/app/api/rdi.py` sostituire `download` con:

```python
@router.get("/runs/{run_id}/download")
def download(run_id: int, file: str | None = Query(None), version: str = Query("corrected", pattern="^(corrected|model)$"),
             db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> Response:
    """Senza `file`: lo zip completo della versione. Con `file`: un singolo file, byte per byte (i CSV escono
    esattamente come validati). `version=corrected` (predefinita) applica le decisioni della revisione;
    `model` dà gli output dei modelli senza interventi. I giri precedenti alla revisione escono com'erano."""
    from app.reptech import rdi_review as RR
    run, _ = _zip(db, ctx, run_id)
    try:
        files = RR.build_delivery(db, run, version).files
    except RR.ReviewError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from None
    if file is None:
        suffix = "_solo_modello" if version == "model" else ""
        name = f"rdi_giro_{run.id}{suffix}.zip"
        return Response(RR.zip_files(files), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})
    if file not in files:
        raise HTTPException(status_code=404, detail="File non presente nei risultati")
    ext = file[file.rfind("."):] if "." in file else ""
    return Response(files[file], media_type=_MEDIA.get(ext, "application/octet-stream"),
                    headers={"Content-Disposition": f'attachment; filename="{file}"'})
```

- [ ] **Step 5: Eseguire, deve passare; poi i test di prodotto (il vecchio e2e deve restare verde)**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_api.py tests/test_rdi_product.py`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/api/rdi_review.py backend/app/api/rdi.py backend/tests/test_rdi_review_api.py
git commit -m "feat(rdi): consegna con controlli §7 e download per versione (con correzioni / solo modello)"
```

---

## Task 15: «Riprova», profilo e «Dati reali» nel giro, anteprima di 6 righe [17]

**Files:**
- Modify: `backend/app/reptech/rdi_jobs.py` (`create_run`, `retry_run`, `preview`)
- Modify: `backend/app/api/rdi.py` (`_run_out`, rotta `retry`)
- Test: `backend/tests/test_rdi_review_api.py`, `backend/tests/test_rdi_product.py`

- [ ] **Step 1: Test che falliscono**
  - in `backend/tests/test_rdi_product.py`, `test_preview_reports_columns_and_errors`: `len(p["test"]["esempi"]) == 5` diventa `len(p["test"]["esempi"]) == 6`;
  - in fondo a `backend/tests/test_rdi_review_api.py`:

```python
def test_retry_creates_a_new_run_with_same_files_and_config(client, db):
    rid = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(LOCAL_ONLY), "label": "Prova"}).json()["id"]
    assert client.post(f"/rdi/runs/{rid}/retry").status_code == 409            # in coda: non si riprova
    r = db.get(RdiRun, rid)
    r.status = "failed"
    db.commit()
    n = client.post(f"/rdi/runs/{rid}/retry")
    assert n.status_code == 202
    new = db.get(RdiRun, n.json()["id"])
    assert new.id != rid and new.status == "queued" and new.label == "Prova (riprova)"
    assert new.train_data == r.train_data and new.config == r.config and new.test_name == r.test_name
    assert client.get(f"/rdi/runs/{rid}").json()["status"] == "failed"        # il giro fallito resta


def test_run_out_has_profile_and_real_data(client, db, db_org_id):
    from app.models import AiConfig
    db.add(AiConfig(org_id=db_org_id, deployments=[], profiles=[], active_profile="Prova 17/12"))
    db.commit()
    d = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(LOCAL_ONLY)}).json()
    assert d["profile"] == "Prova 17/12" and d["real_data"] is False
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_api.py tests/test_rdi_product.py -k "retry or profile or preview_reports"`
Expected: FAIL (405 su `/retry`, `KeyError: 'profile'`, 5 ≠ 6).

- [ ] **Step 3: rdi_jobs** — in `backend/app/reptech/rdi_jobs.py`:
  - import: `from app.models import AiConfig, RdiRun, RdiSettings, WorkerHeartbeat`;
  - in `create_run`, dopo `run_config(cfg)`:
    ```python
    prof = db.query(AiConfig.active_profile).filter(AiConfig.org_id == org_id).scalar()
    if prof:
        cfg["profilo"] = prof                                    # solo descrittivo (intestazione del giro)
    ```
  - in `preview`, `recs[:5]` diventa `recs[:6]`;
  - dopo `cancel`:
    ```python
    RETRYABLE = ("failed", "cancelled")


    def retry_run(db: Session, run: RdiRun, user: str | None) -> RdiRun:
        """Nuovo giro con gli stessi file e la stessa configurazione congelata; il giro di partenza resta."""
        if run.status not in RETRYABLE:
            raise SettingsError("Si può riprovare solo un giro fallito o annullato")
        new = RdiRun(org_id=run.org_id, label=f"{run.label or f'Giro {run.id}'} (riprova)", status="queued",
                     config=dict(run.config or {}), train_name=run.train_name, train_data=run.train_data,
                     test_name=run.test_name, test_data=run.test_data, taxonomy_name=run.taxonomy_name,
                     taxonomy_data=run.taxonomy_data, golden_name=run.golden_name, golden_data=run.golden_data,
                     progress={"stage": "in coda", "frac": 0.0, "log": []}, requested_by=user)
        db.add(new)
        db.commit()
        return new
    ```

- [ ] **Step 4: API** — in `backend/app/api/rdi.py`:
  - in `_run_out`, nel dizionario `out`, dopo `"engines": {...}`:
    ```python
           "profile": (r.config or {}).get("profilo"), "real_data": bool((r.config or {}).get("dati_reali")),
    ```
  - dopo `cancel_run`:
    ```python
    @router.post("/runs/{run_id}/retry", status_code=202)
    def retry_run(run_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
        run = _get_run(db, ctx, run_id, blobs=True)
        try:
            new = J.retry_run(db, run, _user(ctx))
        except J.SettingsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from None
        if app_settings.rdi_inline:
            _spawn_inline()
        return _run_out(new)
    ```

- [ ] **Step 5: Eseguire, deve passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_api.py tests/test_rdi_product.py tests/test_ai_config.py`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/reptech/rdi_jobs.py backend/app/api/rdi.py backend/tests/test_rdi_review_api.py backend/tests/test_rdi_product.py
git commit -m "feat(rdi): riprova di un giro, profilo e dati reali nell'intestazione, anteprima di 6 righe"
```

---

## Task 16: Endpoint dei kit di prova [17]

**Files:**
- Modify: `backend/app/api/rdi.py`
- Test: `backend/tests/test_rdi_review_api.py`

- [ ] **Step 1: Test che fallisce** — in fondo a `backend/tests/test_rdi_review_api.py`:

```python
def test_kit_files_as_base64(client):
    r = client.get("/rdi/kit/B")
    assert r.status_code == 200
    files = r.json()["files"]
    assert set(files) == {"train", "test", "taxonomy", "golden"}
    assert files["train"]["name"].endswith(".xlsx")
    assert base64.b64decode(files["taxonomy"]["data"]).strip().startswith((b"[", b"{"))
    assert r.json()["label"] == "kit B (Excel)"
    assert client.get("/rdi/kit/Z").status_code == 404
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_api.py -k kit`
Expected: FAIL (404 su `/rdi/kit/B`).

- [ ] **Step 3: Implementazione** — in `backend/app/api/rdi.py`, dopo la rotta `rehearsal` (aggiungere `import base64` in testa):

```python
@router.get("/kit/{variant}")
def kit(variant: str, ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """File di un kit finto (A: CSV «;», B: Excel, C: CSV «,» + JSON) per provare il passo «Dati»
    senza materiale della Banca. I file viaggiano in base64: il browser li ricompone come File."""
    from app.reptech.core.rdi.kit import kit_files
    spec = next((r for r in J.REHEARSAL if r[0] == variant.upper()), None)
    if spec is None:
        raise HTTPException(status_code=404, detail="Kit sconosciuto: A, B o C")
    files = kit_files(spec[0], seed=spec[1])
    return {"variant": spec[0], "label": spec[2],
            "files": {k: {"name": n, "data": base64.b64encode(b).decode("ascii")} for k, (n, b) in files.items()}}
```

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/test_rdi_review_api.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/rdi.py backend/tests/test_rdi_review_api.py
git commit -m "feat(rdi): file dei kit di prova per il passo Dati"
```

---

## Task 17: Frontend — API e tipi [17]

**Files:**
- Modify: `frontend/src/api.ts` (sezione «Valutazione su dataset (prova RDI)»)
- Test: `frontend/src/components/reptech/rdi/run/api.test.ts`

- [ ] **Step 1: Test che falliscono** — creare `frontend/src/components/reptech/rdi/run/api.test.ts`:

```ts
import { afterEach, describe, expect, it, vi } from "vitest";
import { deleteRdiDecision, downloadRdi, getRdiDelivery, getRdiKit, getRdiReview, kitFile, listRdiCorrections,
  retryRdiRun, saveRdiDecision } from "@/api";

afterEach(() => vi.restoreAllMocks());
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("API della revisione", () => {
  it("casi di un task, decisione con id codificato, ripristino", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({ cases: [], decision: {}, counts: {} }));
    await getRdiReview(4, "topic");
    expect(spy.mock.calls[0][0]).toBe("/api/rdi/runs/4/review?task=topic");
    await saveRdiDecision(4, "sentiment", "a/b c", "negativo", "ironico");
    const [url, init] = spy.mock.calls[1] as [string, RequestInit];
    expect(url).toBe("/api/rdi/runs/4/review/sentiment/a%2Fb%20c");
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body as string)).toEqual({ value: "negativo", note: "ironico" });
    await saveRdiDecision(4, "topic_modeling", "1", -1);
    expect(JSON.parse((spy.mock.calls[2][1] as RequestInit).body as string)).toEqual({ value: -1, note: null });
    spy.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await deleteRdiDecision(4, "sentiment", "1");
    expect((spy.mock.calls[3][1] as RequestInit).method).toBe("DELETE");
  });
  it("registro, consegna per versione, riprova", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => json({}));
    await listRdiCorrections(2);
    await getRdiDelivery(2, "model");
    await retryRdiRun(2);
    expect(spy.mock.calls.map((c) => c[0])).toEqual(["/api/rdi/runs/2/corrections", "/api/rdi/runs/2/delivery?version=model",
      "/api/rdi/runs/2/retry"]);
    expect((spy.mock.calls[2][1] as RequestInit).method).toBe("POST");
  });
  it("download: versione solo se indicata", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response("x", { status: 200 }));
    await downloadRdi(3, "predizioni_classificazione.csv");
    await downloadRdi(3, undefined, "model");
    expect(spy.mock.calls[0][0]).toBe("/api/rdi/runs/3/download?file=predizioni_classificazione.csv");
    expect(spy.mock.calls[1][0]).toBe("/api/rdi/runs/3/download?version=model");
  });
  it("kit: file in base64 ricomposti come File", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ variant: "A", label: "kit A", files: {
      train: { name: "training_set.csv", data: btoa("id;testo") } } }));
    const k = await getRdiKit("A");
    const f = kitFile(k.files.train);
    expect(f.name).toBe("training_set.csv");
    expect(await f.text()).toBe("id;testo");
  });
  it("422 della decisione: messaggio del backend", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ detail: "Al più 5 topic per post" }, 422));
    await expect(saveRdiDecision(1, "topic", "1", ["a"])).rejects.toThrow("Al più 5 topic");
  });
});
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run/api.test.ts`
Expected: FAIL (`getRdiReview` non esportata).

- [ ] **Step 3: Tipi** — in `frontend/src/api.ts`:
  - rinominare il commento della sezione in `// --- Classificazione testi (prova RDI) ---…`;
  - in `RdiSummary`, dopo `golden?: RdiGoldenScore;`:
    ```ts
      /** Casi incerti segnati per la revisione, per task (giri con revisione). */
      revisione?: Partial<Record<RdiTask, number>>;
    ```
  - in `RdiRun`, dopo `config?: RdiValues; log?: string[];`:
    ```ts
      /** Solo nel dettaglio: avanzamento dal vivo (casi incerti trovati finora, chiamate LLM). */
      live?: { incerti: Partial<Record<RdiTask, number>>; llm: RdiLlmStats | null };
      profile?: string | null; real_data?: boolean;
    ```
  - prima di `export interface RdiFiles`:
    ```ts
    export type RdiTask = "sentiment" | "topic" | "topic_modeling";
    export type RdiVersion = "corrected" | "model";
    /** Valore di una decisione: etichetta di sentiment, lista di topic o id del topic modeling (-1 = outlier). */
    export type RdiValue = string | string[] | number;
    export interface RdiLlmStats { chiamate: number; errori: number; secondi_medi: number | null }
    export interface RdiSimilar { text: string; label: string | string[]; similarity: number }
    export interface RdiSentimentEvidence {
      probabilities: Record<string, number>; margin: number | null;
      local: { label: string; probability: number | null } | null; llm: { label: string } | null;
      rationale: string | null; similar: RdiSimilar[];
    }
    export interface RdiTopicEvidence {
      candidates: { topic: string; probability: number | null; threshold: number | null }[];
      llm_topics: string[] | null; inherited: string[]; rationale: string | null; similar: RdiSimilar[];
    }
    export interface RdiTmRef { id: number; name: string; keywords: string[]; similarity: number | null }
    export interface RdiTmEvidence { topic: RdiTmRef; nearest: RdiTmRef[]; representatives: { post_id: string; text: string }[] }
    export interface RdiDecision { value: RdiValue; confirmed_model: boolean; note: string | null; user: string | null; created_at: string | null }
    export interface RdiCase {
      index: number; post_id: string; text: string; model: RdiValue; uncertainty: number; disagreement: boolean;
      reasons: string[]; evidence: RdiSentimentEvidence | RdiTopicEvidence | RdiTmEvidence; decision: RdiDecision | null;
    }
    export interface RdiTaskCounts { cases: number; reviewed: number; corrected: number }
    export type RdiCounts = Record<RdiTask, RdiTaskCounts>;
    export interface RdiOption { value: string | number; label: string; parent?: string | null; propagate?: boolean }
    export interface RdiReview {
      task: RdiTask; label: string; available: boolean; message: string | null; criterion: string; found: number;
      cases: RdiCase[]; options: RdiOption[]; counts: RdiCounts;
      rationale: { status: string; requested?: number; received?: number } | null;
    }
    export interface RdiCorrectionRow {
      task: RdiTask; task_label: string; post_id: string; text: string; model: RdiValue; value: RdiValue;
      model_label: string; value_label: string; note: string | null; user: string | null; created_at: string | null;
    }
    export interface RdiCheck { file: string; ok: boolean; errori: string[]; avvisi?: string[]; stat?: Record<string, unknown> }
    export interface RdiDelivery {
      version: RdiVersion; available: boolean; message: string | null; validation: RdiCheck[]; counts: RdiCounts;
      golden: RdiGoldenScore | null; tm_names: Record<string, string>; files: string[];
    }
    export interface RdiKitFile { name: string; data: string }
    export interface RdiKit { variant: string; label: string; files: Partial<Record<"train" | "test" | "taxonomy" | "golden", RdiKitFile>> }
    ```

- [ ] **Step 4: Funzioni** — in `frontend/src/api.ts`, sostituire `downloadRdi` e aggiungere dopo di essa:

```ts
export async function downloadRdi(id: number, file?: string, version?: RdiVersion): Promise<{ blob: Blob; name: string }> {
  const p = new URLSearchParams();
  if (file) p.set("file", file);
  if (version) p.set("version", version);
  const q = p.toString() ? `?${p.toString()}` : "";
  const r = await apiFetch(`/rdi/runs/${id}/download${q}`);
  if (!r.ok) await jsonOrError(r, "download");
  const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? file ?? `rdi_giro_${id}.zip`;
  return { blob: await r.blob(), name };
}
export const retryRdiRun = async (id: number) =>
  jsonOrError<RdiRun>(await apiFetch(`/rdi/runs/${id}/retry`, { method: "POST" }), "riprova");
export const getRdiReview = async (id: number, task: RdiTask) =>
  jsonOrError<RdiReview>(await apiFetch(`/rdi/runs/${id}/review?task=${task}`), "revisione");
const reviewUrl = (id: number, task: RdiTask, postId: string) => `/rdi/runs/${id}/review/${task}/${encodeURIComponent(postId)}`;
export const saveRdiDecision = async (id: number, task: RdiTask, postId: string, value: RdiValue, note?: string | null) =>
  jsonOrError<{ decision: RdiDecision; counts: RdiCounts }>(await apiFetch(reviewUrl(id, task, postId),
    { ...rdiJson, method: "PUT", body: JSON.stringify({ value, note: note?.trim() || null }) }), "decisione");
export async function deleteRdiDecision(id: number, task: RdiTask, postId: string): Promise<void> {
  const r = await apiFetch(reviewUrl(id, task, postId), { method: "DELETE" });
  if (!r.ok) await jsonOrError(r, "ripristino");
}
export const listRdiCorrections = async (id: number) =>
  jsonOrError<RdiCorrectionRow[]>(await apiFetch(`/rdi/runs/${id}/corrections`), "registro");
export const getRdiDelivery = async (id: number, version: RdiVersion) =>
  jsonOrError<RdiDelivery>(await apiFetch(`/rdi/runs/${id}/delivery?version=${version}`), "consegna");
export const getRdiKit = async (variant: string) => jsonOrError<RdiKit>(await apiFetch(`/rdi/kit/${variant}`), "kit di prova");
/** File di un kit (base64) come `File` del browser, da usare come un file scelto a mano. */
export function kitFile(f: RdiKitFile): File {
  const bin = atob(f.data);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new File([bytes], f.name);
}
```

- [ ] **Step 5: Eseguire, deve passare (anche i test API esistenti)**

Run: `cd frontend && npx vitest run src/components/reptech/rdi && npx tsc --noEmit -p .`
Expected: PASS, nessun errore di tipo.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api.ts frontend/src/components/reptech/rdi/run/api.test.ts
git commit -m "feat(rdi-ui): API e tipi di revisione, registro, consegna, riprova e kit"
```

---

## Task 18: Frontend — «Classificazione testi», pagina a tutta altezza, parametri «Revisione» in Modelli AI [17]

**Files:**
- Modify: `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/App.tsx`, `frontend/src/lib/navIntent.ts` (solo commento)
- Modify: `frontend/src/components/settings/ai/aiHelpers.ts`, `frontend/src/components/settings/ai/ai.test.tsx`

- [ ] **Step 1: Test che fallisce** — in `frontend/src/components/settings/ai/ai.test.tsx`:
  - nell'array `SCHEMA` aggiungere in fondo: `F("review_margin", "Revisione", { type: "number" }),`
  - l'asserzione su `engineFields` diventa:
    ```ts
    expect(engineFields(SCHEMA).map((f) => f.key)).toEqual(["sentiment_engine", "topic_engine", "tm_sizes", "seed", "review_margin"]);
    ```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd frontend && npx vitest run src/components/settings/ai/ai.test.tsx`
Expected: FAIL (manca `review_margin`).

- [ ] **Step 3: Implementazione**
  - `aiHelpers.ts`: `export const ENGINE_GROUPS = ["Motori", "Topic modeling", "Metriche e riproducibilità", "Revisione"];`
  - `Sidebar.tsx` riga 138: `label="Classificazione testi"`.
  - `App.tsx`:
    - in `TITLES`: `"rt-rdi": "Classificazione testi",`
    - il ramo a tutta altezza diventa (sostituisce `{section === "ai" && canManage ? ( … ) : (`):
      ```tsx
      {(section === "ai" && canManage) || section === "rt-rdi" ? (
        // pagine a tutta altezza: scorre solo il contenuto, le barre dei pulsanti restano fuori
        <div className="flex min-h-0 flex-1 flex-col">
          <Suspense fallback={<div className="p-6"><SectionFallback /></div>}>
            {section === "ai"
              ? <AiSettings onGoRehearsal={() => navigate("rt-rdi", "new")} />
              : <RdiSection onNavigate={navigate} />}
          </Suspense>
        </div>
      ) : (
      ```
    - eliminare il ramo `) : section === "rt-rdi" ? ( <RdiSection onNavigate={navigate} />` dentro l'area che scorre.
  - `navIntent.ts`: nel commento «Valutazione su dataset» → «Classificazione testi».

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd frontend && npx vitest run src/components/settings/ai && npx tsc --noEmit -p .`
Expected: PASS. (`RdiSection` riempirà l'altezza nel Task 26; fino ad allora la pagina resta leggibile ma senza scorrimento proprio: per non lasciare un passo intermedio rotto, in questo task avvolgere temporaneamente il contenuto attuale di `RdiSection` in `<div className="min-h-0 flex-1 overflow-y-auto p-6">…</div>`.)

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/layout/Sidebar.tsx frontend/src/App.tsx frontend/src/lib/navIntent.ts frontend/src/components/settings/ai/aiHelpers.ts frontend/src/components/settings/ai/ai.test.tsx frontend/src/components/reptech/rdi/RdiSection.tsx
git commit -m "feat(rdi-ui): voce «Classificazione testi», pagina a tutta altezza, parametri Revisione nei Motori"
```

---

## Task 19: Frontend — logica pura dei passi, delle scorciatoie e della bozza [17]

**Files:**
- Create: `frontend/src/components/reptech/rdi/run/format.ts`, `steps.ts`, `reviewKeys.ts`, `draft.ts`, `testFixtures.ts`
- Modify: `frontend/src/components/reptech/rdi/RdiRehearsal.tsx` (import da `./run/format`)
- Test: `frontend/src/components/reptech/rdi/run/logic.test.ts`

- [ ] **Step 1: Dati di prova** — creare `frontend/src/components/reptech/rdi/run/testFixtures.ts`:

```ts
import type { RdiCase, RdiCounts, RdiDelivery, RdiPreview, RdiReview, RdiRun } from "@/api";

export const counts = (over: Partial<RdiCounts> = {}): RdiCounts => ({
  sentiment: { cases: 3, reviewed: 1, corrected: 1 }, topic: { cases: 2, reviewed: 0, corrected: 0 },
  topic_modeling: { cases: 1, reviewed: 0, corrected: 0 }, ...over,
});

export const run = (over: Partial<RdiRun> = {}): RdiRun => ({
  id: 7, label: "Prova 17/12 – dataset Banca", status: "done", created_at: "2026-12-17T09:00:00Z",
  started_at: "2026-12-17T09:00:00Z", finished_at: "2026-12-17T09:18:42Z", requested_by: "a@b.it",
  files: { train: "training.xlsx", test: "test.csv", taxonomy: "tassonomia.json" }, has_golden: false,
  stage: "completato", frac: 1, error: null, engines: { sentiment_engine: "auto", topic_engine: "auto", llm_model: "azure/gpt" },
  profile: "Prova 17/12", real_data: true, log: ["lettura", "Task 1 — sentiment: 3 casi incerti segnati per la revisione"],
  live: { incerti: { sentiment: 3, topic: 2, topic_modeling: 1 }, llm: { chiamate: 120, errori: 2, secondi_medi: 1.4 } },
  summary: { ok: true, secondi: 1122, sentiment: { motore: "llm+locale" }, topic_analysis: { motore: "llm+locale" },
    topic_modeling: { metodo: "bertopic", numero_topic: 12 }, validazione: [{ file: "predizioni_classificazione.csv", ok: true, errori: [] }],
    dati: { train: 3000, test: 3000 }, tassonomia: {}, revisione: { sentiment: 3, topic: 2, topic_modeling: 1 } },
  ...over,
});

export const sentimentCase = (over: Partial<RdiCase> = {}): RdiCase => ({
  index: 4, post_id: "p4", text: "Il mutuo? Una favola, come no.", model: "positivo", uncertainty: 0.92, disagreement: true,
  reasons: ["margine", "disaccordo"], decision: null,
  evidence: { probabilities: { positivo: 0.46, negativo: 0.38, neutro: 0.16 }, margin: 0.08,
    local: { label: "positivo", probability: 0.46 }, llm: { label: "negativo" }, rationale: "Tono ironico sul mutuo",
    similar: [{ text: "Che favola la banca", label: "negativo", similarity: 0.81 }] },
  ...over,
});

export const topicCase = (over: Partial<RdiCase> = {}): RdiCase => ({
  index: 2, post_id: "p2", text: "Surroga del mutuo bloccata", model: ["Mutui", "Surroga"], uncertainty: 0.97,
  disagreement: false, reasons: ["vicino alla soglia"], decision: null,
  evidence: { candidates: [{ topic: "Surroga", probability: 0.52, threshold: 0.5 }, { topic: "Carte", probability: 0.41, threshold: 0.45 }],
    llm_topics: ["Surroga"], inherited: ["Mutui"], rationale: null, similar: [] },
  ...over,
});

export const tmCase = (over: Partial<RdiCase> = {}): RdiCase => ({
  index: 9, post_id: "p9", text: "Filiale chiusa ad agosto", model: -1, uncertainty: 1, disagreement: false,
  reasons: ["outlier"], decision: null,
  evidence: { topic: { id: -1, name: "outlier", keywords: [], similarity: null },
    nearest: [{ id: 3, name: "Filiali e orari", keywords: ["filiale", "orari"], similarity: 0.41 }],
    representatives: [{ post_id: "p1", text: "Orari della filiale ridotti" }] },
  ...over,
});

export const review = (over: Partial<RdiReview> = {}): RdiReview => ({
  task: "sentiment", label: "Task 1 — sentiment", available: true, message: null,
  criterion: "margine fra le due classi più probabili sotto 0.15, oppure motore locale e LLM in disaccordo", found: 3,
  cases: [sentimentCase(), sentimentCase({ post_id: "p5", index: 5, disagreement: false, reasons: ["margine"], uncertainty: 0.9,
    decision: { value: "neutro", confirmed_model: false, note: null, user: "a@b.it", created_at: null } }),
    sentimentCase({ post_id: "p6", index: 6, uncertainty: 0.88 })],
  options: [{ value: "negativo", label: "negativo" }, { value: "neutro", label: "neutro" }, { value: "positivo", label: "positivo" }],
  counts: counts(), rationale: { status: "ok", requested: 5, received: 5 }, ...over,
});

export const delivery = (over: Partial<RdiDelivery> = {}): RdiDelivery => ({
  version: "corrected", available: true, message: null, counts: counts(),
  validation: [{ file: "predizioni_classificazione.csv", ok: true, errori: [] }, { file: "assegnazioni_topic_modeling.csv", ok: true, errori: [] },
    { file: "descrizione_topic_modeling.csv", ok: true, errori: [] }],
  golden: null, tm_names: { "3": "Filiali e orari" },
  files: ["assegnazioni_topic_modeling.csv", "descrizione_topic_modeling.csv", "metodologia.md", "metodologia.pdf", "predizioni_classificazione.csv", "report.json"],
  ...over,
});

export const preview = (over: Partial<RdiPreview> = {}): RdiPreview => ({
  ok: true, errors: [],
  taxonomy: { name: "tassonomia.json", topic: 3, macro_topic: 2, specificazioni: 1, con_propagazione: 1, profondita_max: 2, avvisi: [],
    nodi: [{ nome: "Mutui", padre: null, propagazione: false }, { nome: "Surroga", padre: "Mutui", propagazione: true },
      { nome: "Carte", padre: null, propagazione: false }] },
  train: { name: "training.xlsx", formato: "xlsx", separatore: null, codifica: null, intestazione: ["ID", "Post", "Sent", "Topic"],
    colonne: { id: "ID", text: "Post", sentiment: "Sent", topic: "Topic" }, righe: 3000, avvisi: [], avvisi_totali: 0,
    esempi: Array.from({ length: 6 }, (_, i) => ({ id: `t${i}`, testo: `post di prova ${i}`, sentiment: "neutro", topic: ["Carte"] })),
    sentiment: { negativo: 1500, positivo: 900, neutro: 600 }, topic_piu_frequenti: [["Carte", 800], ["Mutui", 600]], senza_topic: 400 },
  test: { name: "test.csv", formato: "csv", separatore: ";", codifica: "utf-8", intestazione: ["id", "testo"],
    colonne: { id: "id", text: "testo" }, righe: 3000, avvisi: [], avvisi_totali: 0,
    esempi: [{ id: "x1", testo: "un post", sentiment: null, topic: null }] },
  ...over,
});
```

- [ ] **Step 2: Test che falliscono** — creare `frontend/src/components/reptech/rdi/run/logic.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { elapsed, fmtValue, mmss, pct } from "./format";
import { bottomBar, canOpen, etaSeconds, initialStep, reachable, stepState, taskRows, uncertainTotal } from "./steps";
import { afterConfirm, filterCases, keyAction, nextCase, toggleTopic } from "./reviewKeys";
import { buildOverrides, canStart, distribution, emptyDraft } from "./draft";
import { preview, review, run } from "./testFixtures";

describe("formato", () => {
  it("tempi, percentuali e valori leggibili", () => {
    expect(mmss(1122)).toBe("18:42");
    expect(mmss(3725)).toBe("1:02:05");
    expect(elapsed(run())).toBe("18:42");
    expect(elapsed(run({ started_at: null }))).toBe("");
    expect(pct(0.456)).toBe("46%");
    expect(pct(null)).toBe("—");
    expect(fmtValue("topic", [], {})).toBe("nessun topic");
    expect(fmtValue("topic", ["Mutui", "Surroga"], {})).toBe("Mutui | Surroga");
    expect(fmtValue("topic_modeling", -1, {})).toBe("-1 · outlier");
    expect(fmtValue("topic_modeling", 3, { "3": "Filiali" })).toBe("3 · Filiali");
    expect(fmtValue("sentiment", "neutro", {})).toBe("neutro");
  });
});

describe("passi", () => {
  it("raggiungibili, iniziale e apribili", () => {
    expect(reachable(null)).toBe(0);
    expect(reachable(run({ status: "running" }))).toBe(1);
    expect(reachable(run())).toBe(3);
    expect(initialStep(null)).toBe(0);
    expect(initialStep(run({ status: "queued" }))).toBe(1);
    expect(initialStep(run())).toBe(2);
    expect(initialStep(run({ summary: { ...run().summary!, revisione: undefined } }))).toBe(3);   // giro vecchio
    expect(canOpen(2, run({ status: "running" }))).toBe(false);                                  // non si salta avanti
    expect(canOpen(0, run({ status: "running" }))).toBe(true);
    expect(stepState(0, 1, run({ status: "running" }))).toBe("done");
    expect(stepState(2, 1, run({ status: "running" }))).toBe("todo");
    expect(stepState(1, 1, run())).toBe("current");
  });
  it("barra in basso: solo pulsanti, azione che avanza a destra", () => {
    expect(bottomBar(0, null, { canStart: false, busy: false })).toEqual({
      left: { id: "cancel-draft", label: "Annulla" }, right: { id: "start", label: "Avvia elaborazione", disabled: true } });
    const running = bottomBar(1, run({ status: "running" }), { canStart: true, busy: false });
    expect([running.left?.label, running.right?.label, running.right?.disabled]).toEqual(["Interrompi", "Vai alla revisione", true]);
    const failed = bottomBar(1, run({ status: "failed" }), { canStart: true, busy: false });
    expect([failed.left?.label, failed.right?.id]).toEqual(["Indietro", "retry"]);
    expect(bottomBar(1, run(), { canStart: true, busy: false }).right).toEqual({ id: "to-review", label: "Vai alla revisione" });
    expect(bottomBar(2, run(), { canStart: true, busy: false }).right?.label).toBe("Vai alla consegna");
    expect(bottomBar(3, run(), { canStart: true, busy: true }).right).toEqual({ id: "download-all", label: "Scarica tutto (.zip)", disabled: true });
    expect(bottomBar(0, run(), { canStart: false, busy: false })).toEqual({ left: null, right: { id: "forward", label: "Avanti" } });
  });
  it("righe per task dagli intervalli di frazione, stima del tempo, incerti", () => {
    const r = run({ status: "running", frac: 0.5, stage: "task 2 — topic analysis", summary: null,
      live: { incerti: { sentiment: 4 }, llm: null } });
    const rows = taskRows(r);
    expect(rows.map((x) => x.state)).toEqual(["done", "running", "todo"]);
    expect(rows[1].frac).toBeCloseTo(0.5);
    expect(rows[0].detail).toContain("4 casi incerti");
    expect(rows[1].detail).toContain("task 2");
    expect(taskRows(run()).every((x) => x.state === "done")).toBe(true);
    const now = new Date("2026-12-17T09:10:00Z").getTime();
    expect(etaSeconds(run({ status: "running", frac: 0.5, finished_at: null }), now)).toBe(600);
    expect(etaSeconds(run({ status: "running", frac: 0.01, finished_at: null }), now)).toBeNull();
    expect(uncertainTotal(run())).toBe(6);
  });
});

describe("scorciatoie della revisione", () => {
  it("tasto → azione per task", () => {
    expect(keyAction("sentiment", "1", { inText: false })).toEqual({ type: "set", value: "negativo" });
    expect(keyAction("sentiment", "3", { inText: false })).toEqual({ type: "set", value: "positivo" });
    expect(keyAction("sentiment", "ArrowDown", { inText: false })).toEqual({ type: "case", delta: 1 });
    expect(keyAction("topic", " ", { inText: false })).toEqual({ type: "toggle" });
    expect(keyAction("topic", "ArrowUp", { inText: false })).toEqual({ type: "move", delta: -1 });
    expect(keyAction("topic", "1", { inText: false })).toBeNull();
    expect(keyAction("topic_modeling", "-", { inText: false })).toEqual({ type: "set", value: -1 });
    expect(keyAction("topic_modeling", " ", { inText: false })).toEqual({ type: "toggle" });
    expect(keyAction("sentiment", "Enter", { inText: false })).toEqual({ type: "confirm" });
    expect(keyAction("sentiment", "s", { inText: false })).toEqual({ type: "skip" });
    expect(keyAction("sentiment", "S", { inText: false })).toEqual({ type: "skip" });
    expect(keyAction("sentiment", "1", { inText: true })).toBeNull();                     // si scrive la motivazione
    expect(keyAction("sentiment", "Enter", { inText: true })).toEqual({ type: "confirm" });
    expect(keyAction("sentiment", "1", { inText: false, mod: true })).toBeNull();
  });
  it("topic attivati (al più 5), filtri, caso successivo", () => {
    expect(toggleTopic(["A"], "B")).toEqual(["A", "B"]);
    expect(toggleTopic(["A", "B"], "A")).toEqual(["B"]);
    expect(toggleTopic(["A", "B", "C", "D", "E"], "F")).toEqual(["A", "B", "C", "D", "E"]);
    const cs = review().cases;
    expect(filterCases(cs, "todo").map((c) => c.post_id)).toEqual(["p4", "p6"]);
    expect(filterCases(cs, "reviewed").map((c) => c.post_id)).toEqual(["p5"]);
    expect(filterCases(cs, "disagreement").map((c) => c.post_id)).toEqual(["p4", "p6"]);
    expect(nextCase(cs, "p4", 1)).toBe("p5");
    expect(nextCase(cs, "p6", 1)).toBe("p6");
    expect(nextCase(cs, null, 1)).toBe("p4");
    expect(afterConfirm(cs, "p4")).toBe("p6");                         // salta i già rivisti
    expect(afterConfirm(cs.map((c) => ({ ...c, decision: c.decision ?? { value: "neutro", confirmed_model: true, note: null, user: null, created_at: null } })), "p4")).toBeNull();
  });
});

describe("bozza del nuovo giro", () => {
  it("override, avvio possibile, distribuzione", () => {
    const d = { ...emptyDraft(), opts: { sentiment_engine: "local" }, realData: true, colsTouched: true,
      trainCols: { id: "ID", text: "Post" }, testCols: { id: "id", text: "testo", sentiment: "x" } };
    expect(buildOverrides(d)).toEqual({ sentiment_engine: "local", dati_reali: true, train_columns: { id: "ID", text: "Post" },
      test_columns: { id: "id", text: "testo" } });
    expect(buildOverrides(emptyDraft())).toEqual({});
    expect(canStart(emptyDraft(), preview())).toBe(false);
    const f = new File(["x"], "a.csv");
    expect(canStart({ ...emptyDraft(), train: f, test: f, taxonomy: f }, preview())).toBe(true);
    expect(canStart({ ...emptyDraft(), train: f, test: f, taxonomy: f }, preview({ ok: false }))).toBe(false);
    const dist = distribution(preview().train);
    expect(dist.sentiment[0]).toEqual(["negativo", 1500, 50]);
    expect(dist.topics[0]).toEqual(["Carte", 800]);
    expect(dist.none).toBe(400);
  });
});
```

- [ ] **Step 3: Eseguire, deve fallire**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run/logic.test.ts`
Expected: FAIL (moduli `./format`, `./steps`, … inesistenti).

- [ ] **Step 4: `format.ts`** — creare `frontend/src/components/reptech/rdi/run/format.ts`:

```ts
import type { RdiRun, RdiRunStatus, RdiTask, RdiValue } from "@/api";
import type { StatusVariant } from "@/design-system";

export const STATUS_LABEL: Record<RdiRunStatus, string> = {
  queued: "In coda", running: "In esecuzione", cancel_requested: "Interruzione…", done: "Completato",
  failed: "Fallito", cancelled: "Interrotto",
};
export const STATUS_VARIANT: Record<RdiRunStatus, StatusVariant> = {
  queued: "neutral", running: "info", cancel_requested: "warning", done: "success", failed: "danger", cancelled: "neutral",
};
export const ACTIVE: RdiRunStatus[] = ["queued", "running", "cancel_requested"];
export const DELIVERABLES = ["predizioni_classificazione.csv", "assegnazioni_topic_modeling.csv", "descrizione_topic_modeling.csv"];
export const METHOD_PDF = "metodologia.pdf";
export const TASKS: RdiTask[] = ["sentiment", "topic", "topic_modeling"];
export const TASK_LABEL: Record<RdiTask, string> = { sentiment: "Sentiment", topic: "Topic", topic_modeling: "Topic modeling" };

export function fmtTime(s: string | null | undefined): string {
  return s ? new Date(s).toLocaleString("it-IT", { dateStyle: "short", timeStyle: "short" }) : "—";
}
export function elapsedSeconds(r: Pick<RdiRun, "started_at" | "finished_at">, now = Date.now()): number | null {
  if (!r.started_at) return null;
  const end = r.finished_at ? new Date(r.finished_at).getTime() : now;
  return Math.max(0, Math.round((end - new Date(r.started_at).getTime()) / 1000));
}
export function mmss(s: number): string {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  const ss = String(sec).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}
export function elapsed(r: Pick<RdiRun, "started_at" | "finished_at">, now = Date.now()): string {
  const s = elapsedSeconds(r, now);
  return s === null ? "" : mmss(s);
}
export const num = (v?: number | null) => (v === undefined || v === null ? "—" : v.toLocaleString("it-IT", { maximumFractionDigits: 2 }));
export const pct = (v?: number | null) => (v === undefined || v === null ? "—" : `${Math.round(v * 100)}%`);

/** Valore leggibile di una decisione o di un output (stesse regole del backend). */
export function fmtValue(task: RdiTask, v: RdiValue, names: Record<string, string>): string {
  if (task === "topic") return Array.isArray(v) && v.length ? v.join(" | ") : "nessun topic";
  if (task === "topic_modeling") {
    const id = Number(v);
    return id === -1 ? "-1 · outlier" : `${id}${names[String(id)] ? ` · ${names[String(id)]}` : ""}`;
  }
  return String(v);
}
```

- [ ] **Step 5: `steps.ts`** — creare `frontend/src/components/reptech/rdi/run/steps.ts`:

```ts
import type { RdiRun, RdiTask } from "@/api";
import { ACTIVE, TASKS, TASK_LABEL, elapsedSeconds } from "./format";

export type Step = 0 | 1 | 2 | 3;
export const STEPS = ["Dati", "Elaborazione", "Revisione", "Consegna"] as const;

/** Passo più avanzato raggiungibile: senza giro solo «Dati»; giro non finito fino a «Elaborazione». */
export function reachable(run: RdiRun | null): Step {
  if (!run) return 0;
  return run.status === "done" ? 3 : 1;
}
/** Dove si apre un giro: in corso → Elaborazione; finito → Revisione (o Consegna per i giri senza revisione). */
export function initialStep(run: RdiRun | null): Step {
  if (!run) return 0;
  if (run.status !== "done") return 1;
  return run.summary?.revisione ? 2 : 3;
}
export const canOpen = (step: Step, run: RdiRun | null) => step <= reachable(run);
export function stepState(i: Step, current: Step, run: RdiRun | null): "current" | "done" | "todo" {
  if (i === current) return "current";
  const top = reachable(run);
  return i <= top && (i < top || run?.status === "done") ? "done" : "todo";
}

export type ActionId = "cancel-draft" | "start" | "forward" | "stop" | "to-review" | "retry" | "back" | "to-delivery" | "download-all";
export interface BarAction { id: ActionId; label: string; disabled?: boolean }
export interface Bar { left: BarAction | null; right: BarAction | null }

/** Barra in basso: a sinistra l'azione secondaria, a destra quella che fa avanzare. */
export function bottomBar(step: Step, run: RdiRun | null, o: { canStart: boolean; busy: boolean }): Bar {
  if (step === 0) {
    return run ? { left: null, right: { id: "forward", label: "Avanti" } }
      : { left: { id: "cancel-draft", label: "Annulla" },
          right: { id: "start", label: "Avvia elaborazione", ...(!o.canStart || o.busy ? { disabled: true } : {}) } };
  }
  if (step === 1) {
    if (run && ACTIVE.includes(run.status)) {
      return { left: { id: "stop", label: "Interrompi", ...(run.status === "cancel_requested" ? { disabled: true } : {}) },
               right: { id: "to-review", label: "Vai alla revisione", disabled: true } };
    }
    if (run && run.status !== "done") return { left: { id: "back", label: "Indietro" }, right: { id: "retry", label: "Riprova", ...(o.busy ? { disabled: true } : {}) } };
    return { left: { id: "back", label: "Indietro" }, right: { id: "to-review", label: "Vai alla revisione" } };
  }
  if (step === 2) return { left: { id: "back", label: "Indietro" }, right: { id: "to-delivery", label: "Vai alla consegna" } };
  return { left: { id: "back", label: "Indietro" },
           right: { id: "download-all", label: "Scarica tutto (.zip)", ...(o.busy ? { disabled: true } : {}) } };
}

/** Intervalli di avanzamento usati dal runner per ciascun task. */
const RANGES: Record<RdiTask, [number, number]> = { sentiment: [0.2, 0.4], topic: [0.4, 0.6], topic_modeling: [0.6, 0.9] };
const SUMMARY_KEY = { sentiment: "sentiment", topic: "topic_analysis", topic_modeling: "topic_modeling" } as const;
export interface TaskRow { task: RdiTask; label: string; state: "todo" | "running" | "done" | "stopped"; frac: number; detail: string }

export function taskRows(run: RdiRun): TaskRow[] {
  const done = run.status === "done";
  const f = done ? 1 : run.frac;
  return TASKS.map((task) => {
    const [a, b] = RANGES[task];
    const state: TaskRow["state"] = done || f >= b ? "done" : f >= a ? (ACTIVE.includes(run.status) ? "running" : "stopped") : "todo";
    const n = run.live?.incerti?.[task] ?? run.summary?.revisione?.[task];
    const err = (run.summary?.[SUMMARY_KEY[task]] as { errore?: string } | undefined)?.errore;
    const parts = [state === "running" ? run.stage ?? "" : "", n !== undefined ? `${n} casi incerti` : "",
      err ? `fallito: ${err}` : ""].filter(Boolean);
    return { task, label: TASK_LABEL[task], state, frac: Math.min(1, Math.max(0, (f - a) / (b - a))), detail: parts.join(" · ") };
  });
}
/** Stima del tempo residuo in secondi (lineare sulla frazione); null finché non è attendibile. */
export function etaSeconds(run: RdiRun, now = Date.now()): number | null {
  const s = elapsedSeconds(run, now);
  if (s === null || !ACTIVE.includes(run.status) || run.frac < 0.05) return null;
  return Math.round((s / run.frac) * (1 - run.frac));
}
export function uncertainTotal(run: RdiRun): number {
  const src = run.live?.incerti && Object.keys(run.live.incerti).length ? run.live.incerti : run.summary?.revisione ?? {};
  return Object.values(src).reduce<number>((a, b) => a + (b ?? 0), 0);
}
```

- [ ] **Step 6: `reviewKeys.ts`** — creare `frontend/src/components/reptech/rdi/run/reviewKeys.ts`:

```ts
import type { RdiCase, RdiTask, RdiValue } from "@/api";

export const SENTIMENT_KEYS: Record<string, string> = { "1": "negativo", "2": "neutro", "3": "positivo" };
export const MAX_TOPICS = 5;

export type KeyAction =
  | { type: "set"; value: RdiValue }        // sentiment 1/2/3, topic modeling «-»
  | { type: "toggle" }                       // spazio: topic evidenziato (topic) o scelta evidenziata (topic modeling)
  | { type: "move"; delta: 1 | -1 }          // frecce: evidenziazione (topic, topic modeling)
  | { type: "case"; delta: 1 | -1 }          // frecce: caso precedente/successivo (sentiment)
  | { type: "confirm" } | { type: "skip" };

/** Tasto → azione. Dentro un campo di testo vale solo Invio (si sta scrivendo la motivazione). */
export function keyAction(task: RdiTask, key: string, o: { inText: boolean; mod?: boolean }): KeyAction | null {
  if (o.mod) return null;
  if (key === "Enter") return { type: "confirm" };
  if (o.inText) return null;
  if (key === "s" || key === "S") return { type: "skip" };
  const arrow = key === "ArrowDown" ? 1 : key === "ArrowUp" ? -1 : 0;
  if (task === "sentiment") {
    if (SENTIMENT_KEYS[key]) return { type: "set", value: SENTIMENT_KEYS[key] };
    return arrow ? { type: "case", delta: arrow } : null;
  }
  if (arrow) return { type: "move", delta: arrow };
  if (key === " ") return { type: "toggle" };
  if (task === "topic_modeling" && key === "-") return { type: "set", value: -1 };
  return null;
}

export function toggleTopic(current: string[], topic: string, max = MAX_TOPICS): string[] {
  if (current.includes(topic)) return current.filter((t) => t !== topic);
  return current.length >= max ? current : [...current, topic];
}

export type Filter = "todo" | "disagreement" | "reviewed";
export const FILTER_LABEL: Record<Filter, string> = { todo: "Da rivedere", disagreement: "Disaccordo", reviewed: "Rivisti" };
export function filterCases(cases: RdiCase[], f: Filter): RdiCase[] {
  if (f === "todo") return cases.filter((c) => !c.decision);
  if (f === "reviewed") return cases.filter((c) => !!c.decision);
  return cases.filter((c) => c.disagreement);
}
export function nextCase(cases: RdiCase[], current: string | null, delta: 1 | -1): string | null {
  if (!cases.length) return null;
  const i = cases.findIndex((c) => c.post_id === current);
  if (i < 0) return cases[0].post_id;
  return cases[Math.min(cases.length - 1, Math.max(0, i + delta))].post_id;
}
/** Dopo una conferma: il primo caso non ancora rivisto dopo quello corrente (poi dall'inizio); null se finiti. */
export function afterConfirm(cases: RdiCase[], current: string): string | null {
  const i = cases.findIndex((c) => c.post_id === current);
  const order = [...cases.slice(i + 1), ...cases.slice(0, Math.max(0, i))];
  return order.find((c) => !c.decision && c.post_id !== current)?.post_id ?? null;
}
```

- [ ] **Step 7: `draft.ts`** — creare `frontend/src/components/reptech/rdi/run/draft.ts`:

```ts
import type { RdiColumns, RdiFiles, RdiKit, RdiPreview, RdiTablePreview, RdiValues } from "@/api";
import { kitFile } from "@/api";

export const RUN_KEYS = ["sentiment_engine", "topic_engine", "llm_model", "llm_topic_names", "embedding_model"];
export interface Draft {
  train: File | null; test: File | null; taxonomy: File | null; golden: File | null; label: string;
  opts: RdiValues; realData: boolean; trainCols: RdiColumns; testCols: RdiColumns; colsTouched: boolean;
}
export const emptyDraft = (): Draft => ({ train: null, test: null, taxonomy: null, golden: null, label: "", opts: {},
  realData: false, trainCols: {}, testCols: {}, colsTouched: false });
export function draftFiles(d: Draft): RdiFiles | null {
  return d.train && d.test && d.taxonomy ? { train: d.train, test: d.test, taxonomy: d.taxonomy, golden: d.golden } : null;
}
/** Modifiche del singolo giro: motori, dati reali, colonne scelte a mano (il test ha solo id e testo). */
export function buildOverrides(d: Draft): Record<string, unknown> {
  const o: Record<string, unknown> = { ...d.opts };
  if (d.realData) o.dati_reali = true;
  if (d.colsTouched) { o.train_columns = d.trainCols; o.test_columns = { id: d.testCols.id, text: d.testCols.text }; }
  return o;
}
export const canStart = (d: Draft, p: RdiPreview | null) => !!draftFiles(d) && !!p?.ok;
export function distribution(t: RdiTablePreview | null) {
  const s = Object.entries(t?.sentiment ?? {});
  const tot = s.reduce((a, [, n]) => a + n, 0) || 1;
  return { sentiment: s.sort((a, b) => b[1] - a[1]).map(([k, n]) => [k, n, Math.round((n / tot) * 100)] as [string, number, number]),
           topics: (t?.topic_piu_frequenti ?? []) as [string, number][], none: t?.senza_topic ?? 0 };
}
/** Bozza con i file di un kit di prova (golden compreso). */
export function kitDraft(d: Draft, kit: RdiKit): Draft {
  const f = (k: keyof RdiKit["files"]) => (kit.files[k] ? kitFile(kit.files[k]!) : null);
  return { ...d, train: f("train"), test: f("test"), taxonomy: f("taxonomy"), golden: f("golden"),
    label: d.label || `Kit di prova ${kit.variant}`, trainCols: {}, testCols: {}, colsTouched: false };
}
```

- [ ] **Step 8: RdiRehearsal** — in `frontend/src/components/reptech/rdi/RdiRehearsal.tsx` la riga `import { STATUS_LABEL, elapsed } from "./RdiRunView";` diventa `import { STATUS_LABEL, elapsed } from "./run/format";`.

- [ ] **Step 9: Eseguire, deve passare**

Run: `cd frontend && npx vitest run src/components/reptech/rdi && npx tsc --noEmit -p .`
Expected: PASS.

- [ ] **Step 10: Commit**

```bash
git add frontend/src/components/reptech/rdi/run/format.ts frontend/src/components/reptech/rdi/run/steps.ts frontend/src/components/reptech/rdi/run/reviewKeys.ts frontend/src/components/reptech/rdi/run/draft.ts frontend/src/components/reptech/rdi/run/testFixtures.ts frontend/src/components/reptech/rdi/run/logic.test.ts frontend/src/components/reptech/rdi/RdiRehearsal.tsx
git commit -m "feat(rdi-ui): logica pura di passi, barra, scorciatoie della revisione e bozza del giro"
```

---

## Task 20: Frontend — intestazione, stepper, barra in basso [17]

**Files:**
- Create: `frontend/src/components/reptech/rdi/run/Stepper.tsx`, `BottomBar.tsx`, `RunHeader.tsx`
- Test: `frontend/src/components/reptech/rdi/run/chrome.test.tsx`

- [ ] **Step 1: Test che falliscono** — creare `frontend/src/components/reptech/rdi/run/chrome.test.tsx`:

```tsx
import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { BottomBar } from "./BottomBar";
import { RunHeader, runSubtitle } from "./RunHeader";
import { Stepper } from "./Stepper";
import { bottomBar } from "./steps";
import { run } from "./testFixtures";

const noop = () => {};

describe("intestazione del giro", () => {
  it("breadcrumb, nome, file e profilo, dati reali, stato, tempo, stepper", () => {
    const html = renderToStaticMarkup(<RunHeader run={run()} draftLabel="" step={2} onStep={noop} onBack={noop} />);
    expect(html).toContain("Classificazione testi");
    expect(html).toContain("Prova 17/12 – dataset Banca");
    expect(html).toContain("Training training.xlsx · test test.csv · tassonomia tassonomia.json · profilo Prova 17/12");
    expect(html).toContain("Dati reali");
    expect(html).toContain("Completato");
    expect(html).toContain("⏱ 18:42 dall&#x27;inizio");
    expect((html.match(/aria-current="step"/g) ?? []).length).toBe(1);
    for (const s of ["Dati", "Elaborazione", "Revisione", "Consegna"]) expect(html).toContain(s);
  });
  it("nuovo giro: titolo dalla bozza, niente stato né tempo", () => {
    const html = renderToStaticMarkup(<RunHeader run={null} draftLabel="" step={0} onStep={noop} onBack={noop} />);
    expect(html).toContain("Nuovo giro");
    expect(html).not.toContain("dall&#x27;inizio");
    expect(runSubtitle(run({ profile: null }))).toBe("Training training.xlsx · test test.csv · tassonomia tassonomia.json");
  });
});

describe("stepper", () => {
  it("non si salta avanti: senza giro solo «Dati» è apribile", () => {
    const html = renderToStaticMarkup(<Stepper current={0} run={null} onStep={noop} />);
    expect((html.match(/disabled=""/g) ?? []).length).toBe(3);
  });
  it("giro finito: tutti i passi apribili", () => {
    expect(renderToStaticMarkup(<Stepper current={3} run={run()} onStep={noop} />)).not.toContain('disabled=""');
  });
});

describe("barra in basso", () => {
  it("solo pulsanti: secondaria a sinistra, avanzamento a destra", () => {
    const html = renderToStaticMarkup(<BottomBar bar={bottomBar(3, run(), { canStart: true, busy: false })} onAction={noop} />);
    expect((html.match(/<button/g) ?? []).length).toBe(2);
    expect(html.indexOf("Indietro")).toBeLessThan(html.indexOf("Scarica tutto (.zip)"));
    const start = renderToStaticMarkup(<BottomBar bar={bottomBar(0, null, { canStart: false, busy: false })} onAction={noop} />);
    expect(start).toMatch(/disabled=""[^>]*>Avvia elaborazione/);
  });
});
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run/chrome.test.tsx`
Expected: FAIL (moduli inesistenti).

- [ ] **Step 3: `Stepper.tsx`**

```tsx
import { Check } from "lucide-react";
import type { RdiRun } from "@/api";
import { cn } from "@/lib/utils";
import { STEPS, type Step, canOpen, stepState } from "./steps";

/** Stepper 1 Dati → 2 Elaborazione → 3 Revisione → 4 Consegna: si torna ai passi fatti, non si salta avanti. */
export function Stepper({ current, run, onStep }: { current: Step; run: RdiRun | null; onStep: (s: Step) => void }) {
  return (
    <ol className="flex flex-wrap items-center gap-1 pb-3" aria-label="Passi del giro">
      {STEPS.map((label, i) => {
        const s = i as Step;
        const st = stepState(s, current, run);
        const open = canOpen(s, run);
        return (
          <li key={label} className="flex items-center gap-1">
            {i > 0 && <span className="h-px w-6 bg-border" aria-hidden="true" />}
            <button type="button" disabled={!open} aria-current={st === "current" ? "step" : undefined} onClick={() => onStep(s)}
              className={cn("flex items-center gap-2 rounded-full px-3 py-1 text-sm",
                st === "current" ? "bg-primary text-primary-foreground" : st === "done" ? "text-primary hover:bg-accent" : "text-muted-foreground",
                !open && "cursor-not-allowed opacity-60")}>
              <span className={cn("grid h-5 w-5 place-items-center rounded-full border text-xs",
                st === "current" ? "border-primary-foreground" : st === "done" ? "border-primary" : "border-border")}>
                {st === "done" ? <Check className="h-3 w-3" aria-hidden="true" /> : i + 1}
              </span>
              {label}
            </button>
          </li>
        );
      })}
    </ol>
  );
}
```

- [ ] **Step 4: `BottomBar.tsx`**

```tsx
import { Button } from "@/design-system";
import type { ActionId, Bar } from "./steps";

/** Barra fuori dall'area che scorre, solo pulsanti (stesso schema della barra «Salva» di Modelli AI). */
export function BottomBar({ bar, onAction }: { bar: Bar; onAction: (id: ActionId) => void }) {
  const { left, right } = bar;
  return (
    <div className="flex shrink-0 items-center justify-between gap-2 border-t bg-card px-6 py-3" role="toolbar" aria-label="Azioni del passo">
      <div>{left && <Button variant="outline" disabled={left.disabled} onClick={() => onAction(left.id)}>{left.label}</Button>}</div>
      <div>{right && <Button disabled={right.disabled} onClick={() => onAction(right.id)}>{right.label}</Button>}</div>
    </div>
  );
}
```

- [ ] **Step 5: `RunHeader.tsx`**

```tsx
import type { RdiRun } from "@/api";
import { PageHeader, StatusBadge, typography } from "@/design-system";
import { cn } from "@/lib/utils";
import { ACTIVE, STATUS_LABEL, STATUS_VARIANT, elapsed } from "./format";
import { Stepper } from "./Stepper";
import type { Step } from "./steps";

export function runSubtitle(run: RdiRun | null): string {
  if (!run) return "Carica i file, controlla cosa è stato letto e avvia l'elaborazione";
  return [`Training ${run.files.train}`, `test ${run.files.test}`, `tassonomia ${run.files.taxonomy}`,
    run.profile ? `profilo ${run.profile}` : ""].filter(Boolean).join(" · ");
}

export function RunHeader({ run, draftLabel, step, onStep, onBack, now }: {
  run: RdiRun | null; draftLabel: string; step: Step; onStep: (s: Step) => void; onBack: () => void; now?: number;
}) {
  const time = run ? elapsed(run, now) : "";
  return (
    <PageHeader band title={run ? run.label || `Giro n. ${run.id}` : draftLabel || "Nuovo giro"} subtitle={runSubtitle(run)}
      breadcrumb={
        <nav aria-label="Percorso" className={typography.caption}>
          <button type="button" className="hover:underline" onClick={onBack}>Classificazione testi</button>
          <span aria-hidden="true"> › </span>
          <span>{run ? `Giro n. ${run.id}` : "Nuovo giro"}</span>
        </nav>}
      actions={<>
        {run?.real_data && <StatusBadge variant="warning">Dati reali</StatusBadge>}
        {run && <StatusBadge variant={STATUS_VARIANT[run.status]} dot={ACTIVE.includes(run.status)}>{STATUS_LABEL[run.status]}</StatusBadge>}
        {time && <span className={cn(typography.caption, "tabular-nums")}>{`⏱ ${time} dall'inizio`}</span>}
      </>}>
      <Stepper current={step} run={run} onStep={onStep} />
    </PageHeader>
  );
}
```

- [ ] **Step 6: Eseguire, deve passare**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run && npx tsc --noEmit -p .`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/components/reptech/rdi/run/Stepper.tsx frontend/src/components/reptech/rdi/run/BottomBar.tsx frontend/src/components/reptech/rdi/run/RunHeader.tsx frontend/src/components/reptech/rdi/run/chrome.test.tsx
git commit -m "feat(rdi-ui): intestazione del giro con stepper e barra in basso"
```

---

## Task 21: Frontend — passo 2 «Elaborazione» [17]

**Files:**
- Create: `frontend/src/components/reptech/rdi/run/ProcessingStep.tsx`
- Test: `frontend/src/components/reptech/rdi/run/processing.test.tsx`

- [ ] **Step 1: Test che falliscono** — creare `frontend/src/components/reptech/rdi/run/processing.test.tsx`:

```tsx
import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ProcessingView } from "./ProcessingStep";
import { run } from "./testFixtures";

describe("passo Elaborazione", () => {
  it("in corso: righe per task, tre indicatori, registro", () => {
    const now = new Date("2026-12-17T09:10:00Z").getTime();
    const r = run({ status: "running", frac: 0.5, finished_at: null, stage: "task 2 — topic analysis: LLM", summary: null,
      live: { incerti: { sentiment: 3 }, llm: { chiamate: 120, errori: 2, secondi_medi: 1.4 } } });
    const html = renderToStaticMarkup(<ProcessingView run={r} now={now} />);
    expect(html).toContain("10:00");
    expect(html).toContain("stima residua ~10:00");
    expect(html).toContain("120");
    expect(html).toContain("2 errori · 1,4 s in media");
    expect(html).toContain("3 casi incerti");
    expect(html).toContain("task 2 — topic analysis: LLM");
    expect((html.match(/role="progressbar"/g) ?? []).length).toBe(3);
    expect(html).toContain('aria-valuenow="50"');
    expect(html).toContain("Task 1 — sentiment: 3 casi incerti segnati per la revisione");
  });
  it("fallito: errore in evidenza", () => {
    const html = renderToStaticMarkup(<ProcessingView run={run({ status: "failed", error: "boom", frac: 0.3, summary: null })} />);
    expect(html).toContain("Il giro non è andato a buon fine: boom");
    expect(html).toContain('role="alert"');
  });
  it("in coda e senza LLM", () => {
    const html = renderToStaticMarkup(<ProcessingView run={run({ status: "queued", started_at: null, finished_at: null, frac: 0,
      summary: null, live: { incerti: {}, llm: null } })} />);
    expect(html).toContain("In attesa del worker ML");
    expect(html).toContain("LLM non usato o non ancora chiamato");
  });
});
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run/processing.test.tsx`
Expected: FAIL (modulo inesistente).

- [ ] **Step 3: Implementazione** — creare `frontend/src/components/reptech/rdi/run/ProcessingStep.tsx`:

```tsx
import type { RdiRun } from "@/api";
import { Card, CardContent, CardHeader, InlineMessage, StatusBadge, typography, type StatusVariant } from "@/design-system";
import { elapsedSeconds, mmss, num } from "./format";
import { type TaskRow, etaSeconds, taskRows, uncertainTotal } from "./steps";

const ROW_STATE: Record<TaskRow["state"], [StatusVariant, string]> = {
  todo: ["neutral", "In attesa"], running: ["info", "In corso"], done: ["success", "Fatto"], stopped: ["danger", "Fermo"],
};

function Indicator({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <Card><CardContent className="space-y-1 py-4">
      <div className={typography.label}>{label}</div>
      <div className="text-2xl font-semibold tabular-nums">{value}</div>
      <div className={typography.caption}>{hint}</div>
    </CardContent></Card>
  );
}

function TaskLine({ r }: { r: TaskRow }) {
  const [variant, text] = ROW_STATE[r.state];
  const p = Math.round(r.frac * 100);
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium">{r.label}</span>
        <StatusBadge variant={variant} dot={r.state === "running"}>{text}</StatusBadge>
      </div>
      <div className="h-2 w-full overflow-hidden rounded bg-muted" role="progressbar" aria-label={r.label}
        aria-valuemin={0} aria-valuemax={100} aria-valuenow={p}>
        <div className="h-full bg-primary transition-all" style={{ width: `${Math.max(2, p)}%` }} />
      </div>
      {r.detail && <p className={typography.caption}>{r.detail}</p>}
    </div>
  );
}

/** Passo 2: avanzamento per task, indicatori (tempo, LLM, casi incerti) e registro. */
export function ProcessingView({ run, now = Date.now() }: { run: RdiRun; now?: number }) {
  const secs = elapsedSeconds(run, now);
  const eta = etaSeconds(run, now);
  const llm = run.live?.llm;
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
      <div className="space-y-6">
        {run.status === "failed" && <InlineMessage tone="error">{`Il giro non è andato a buon fine: ${run.error ?? "errore sconosciuto"}`}</InlineMessage>}
        {run.status === "cancelled" && <InlineMessage tone="info">Giro interrotto: «Riprova» lo rilancia con gli stessi file e la stessa configurazione.</InlineMessage>}
        {run.status === "queued" && <InlineMessage tone="info">In attesa del worker ML…</InlineMessage>}
        <div className="grid gap-3 sm:grid-cols-3">
          <Indicator label="Tempo trascorso" value={secs === null ? "—" : mmss(secs)}
            hint={eta !== null ? `stima residua ~${mmss(eta)}` : run.status === "done" ? "completato" : "stima non ancora disponibile"} />
          <Indicator label="Chiamate LLM" value={llm ? String(llm.chiamate) : "—"}
            hint={llm ? `${llm.errori} errori · ${num(llm.secondi_medi)} s in media` : "LLM non usato o non ancora chiamato"} />
          <Indicator label="Casi incerti" value={String(uncertainTotal(run))} hint="trovati finora, da rivedere al passo 3" />
        </div>
        <Card>
          <CardHeader title="Task" description="Fase corrente, avanzamento e dettaglio" />
          <CardContent className="space-y-4 py-4">{taskRows(run).map((r) => <TaskLine key={r.task} r={r} />)}</CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader title="Registro" />
        <CardContent className="py-4">
          <pre aria-live="polite" className="max-h-[60vh] overflow-y-auto whitespace-pre-wrap text-xs">{(run.log ?? []).join("\n") || "—"}</pre>
        </CardContent>
      </Card>
    </div>
  );
}
```

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run && npx tsc --noEmit -p .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/reptech/rdi/run/ProcessingStep.tsx frontend/src/components/reptech/rdi/run/processing.test.tsx
git commit -m "feat(rdi-ui): passo Elaborazione con righe per task, indicatori e registro"
```

---

## Task 22: Frontend — passo 1 «Dati» (con «Kit di prova») [17]

**Files:**
- Create: `frontend/src/components/reptech/rdi/run/DataStep.tsx`
- Test: `frontend/src/components/reptech/rdi/run/data.test.tsx`

- [ ] **Step 1: Test che falliscono** — creare `frontend/src/components/reptech/rdi/run/data.test.tsx`:

```tsx
import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { RdiField, RdiSettingsResponse } from "@/api";
import { DataStepView, DataSummary } from "./DataStep";
import { emptyDraft } from "./draft";
import { preview, run } from "./testFixtures";

const noop = () => {};
const F = (key: string, over: Partial<RdiField> = {}): RdiField =>
  ({ key, group: "Motori", type: "text", label: `L ${key}`, description: "D", default: "", ...over });
const SETTINGS: RdiSettingsResponse = {
  schema: [F("sentiment_engine", { type: "select", options: [{ value: "auto", label: "Automatico" }] }),
    F("topic_engine", { type: "select", options: [{ value: "auto", label: "Automatico" }] }), F("llm_model", { type: "model" }),
    F("llm_topic_names", { type: "bool" }), F("embedding_model")],
  values: { sentiment_engine: "auto" }, defaults: {}, models: [],
};
const file = (n: string) => new File(["x"], n);
const full = { ...emptyDraft(), train: file("training.xlsx"), test: file("test.csv"), taxonomy: file("tassonomia.json"),
  opts: { sentiment_engine: "auto" }, trainCols: { id: "ID", text: "Post", sentiment: "Sent", topic: "Topic" }, testCols: { id: "id", text: "testo" } };
const view = (over: Partial<Parameters<typeof DataStepView>[0]> = {}) => renderToStaticMarkup(
  <DataStepView draft={full} onChange={noop} preview={preview()} previewBusy={false} settings={SETTINGS} busy={false}
    onReread={noop} onKit={noop} onRehearsal={noop} {...over} />);

describe("passo Dati", () => {
  it("tre file con quanto è stato capito, anteprima di 6 righe, colonne riconosciute", () => {
    const html = view();
    expect(html).toContain("Training set");
    expect(html).toContain("training.xlsx · 3000 righe");
    expect(html).toContain("3 topic (2 macro-topic, 1 specificazioni), 1 con propagazione");
    expect(html).toContain("post di prova 5");
    expect((html.match(/<tr/g) ?? []).length).toBeGreaterThanOrEqual(7);
    expect(html).toMatch(/<option value="Post" selected="">Post<\/option>/);
  });
  it("colonna destra: configurazione, dati reali, distribuzione, kit di prova", () => {
    const html = view();
    expect(html).toContain("Configurazione del giro");
    expect(html).toContain('id="rdi-sentiment_engine"');
    expect(html).toContain('id="rdi-dati-reali"');
    expect(html).toContain("negativo 1500 (50%)");
    expect(html).toContain("Carte (800)");
    expect(html).toContain("Usa un kit di prova");
    expect(html).toContain("Kit B (Excel)");
  });
  it("errori dell'anteprima e rilettura con le colonne scelte", () => {
    const html = view({ preview: preview({ ok: false, errors: ["Training: colonna del testo non trovata"] }),
      draft: { ...full, colsTouched: true } });
    expect(html).toContain("Training: colonna del testo non trovata");
    expect(html).toContain("Rileggi con queste colonne");
  });
  it("senza file: invito a caricarli", () => {
    const html = view({ draft: emptyDraft(), preview: null });
    expect(html).toContain("Carica training, test e tassonomia");
  });
  it("giro già avviato: riepilogo in sola lettura", () => {
    const html = renderToStaticMarkup(<DataSummary run={run({ config: { sentiment_engine: "auto", topic_engine: "local", llm_model: "azure/gpt" } })} />);
    expect(html).toContain("training.xlsx");
    expect(html).toContain("azure/gpt");
    expect(html).toContain("Dati reali");
  });
});
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run/data.test.tsx`
Expected: FAIL (modulo inesistente).

- [ ] **Step 3: Implementazione** — creare `frontend/src/components/reptech/rdi/run/DataStep.tsx`:

```tsx
import { Fragment } from "react";
import { AlertTriangle } from "lucide-react";
import type { RdiColumns, RdiPreview, RdiRun, RdiSettingsResponse, RdiTablePreview, RdiValues } from "@/api";
import { Button, Card, CardContent, CardHeader, EmptyState, InlineMessage, NativeSelect, TableSkeleton, TextInput,
  typography } from "@/design-system";
import { FileInput } from "@/components/ui/file-input";
import { FieldControl } from "../RdiConfig";
import { type Draft, RUN_KEYS, distribution } from "./draft";

const ACCEPT_TABLE = ".csv,.tsv,.txt,.xlsx,.json";
const ROLE_LABEL: Record<string, string> = { id: "Identificativo", text: "Testo", sentiment: "Sentiment", topic: "Topic" };
export const KITS: { variant: "A" | "B" | "C"; label: string }[] = [
  { variant: "A", label: "Kit A (CSV ;)" }, { variant: "B", label: "Kit B (Excel)" }, { variant: "C", label: "Kit C (CSV , + JSON)" },
];

export function FileSlot({ label, accept, file, onFile, info }: {
  label: string; accept: string; file: File | null; onFile: (f: File | null) => void; info?: string | null;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border px-4 py-3">
      <div className="min-w-0">
        <div className={typography.subheading}>{label}</div>
        <div className={typography.caption}>{file ? info ?? file.name : "Nessun file"}</div>
      </div>
      <FileInput accept={accept} label={label} file={file} onFile={onFile} />
    </div>
  );
}

function ColumnSelects({ t, roles, cols, onCol }: { t: RdiTablePreview; roles: string[]; cols: RdiColumns; onCol: (role: string, col: string | null) => void }) {
  return (
    <div className="grid gap-3 sm:grid-cols-4">
      {roles.map((role) => (
        <label key={role} className="space-y-1">
          <span className={typography.label}>{ROLE_LABEL[role]}</span>
          <NativeSelect value={cols[role] ?? ""} onChange={(e) => onCol(role, e.target.value || null)}>
            <option value="">— nessuna —</option>
            {t.intestazione.map((h) => <option key={h} value={h}>{h}</option>)}
          </NativeSelect>
        </label>
      ))}
    </div>
  );
}

export function PreviewCard({ title, t, roles, cols, onCol }: {
  title: string; t: RdiTablePreview; roles: string[]; cols: RdiColumns; onCol: (role: string, col: string | null) => void;
}) {
  const sep = t.separatore ? ` · separatore «${t.separatore === "\t" ? "tab" : t.separatore}»` : "";
  return (
    <Card>
      <CardHeader title={`${title}: ${t.name}`} description={`${t.righe} righe · ${t.formato}${sep}${t.codifica ? ` · ${t.codifica}` : ""}`} />
      <CardContent className="space-y-3 py-4">
        <ColumnSelects t={t} roles={roles} cols={cols} onCol={onCol} />
        {t.avvisi_totali > 0 && (
          <p className="flex items-center gap-1 text-xs text-warn"><AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
            {`${t.avvisi_totali} anomalie (segnalate, non corrette): ${t.avvisi.slice(0, 3).join("; ")}`}</p>
        )}
        <table className="w-full table-fixed text-xs">
          <thead className={typography.label}><tr><th className="w-20 text-left">id</th><th className="text-left">testo</th>
            {roles.includes("sentiment") && <th className="w-20 text-left">sentiment</th>}
            {roles.includes("topic") && <th className="w-48 text-left">topic</th>}</tr></thead>
          <tbody className="divide-y">
            {t.esempi.slice(0, 6).map((r) => (
              <tr key={r.id}><td className="truncate py-1">{r.id}</td><td className="truncate" title={r.testo}>{r.testo}</td>
                {roles.includes("sentiment") && <td>{r.sentiment ?? "—"}</td>}
                {roles.includes("topic") && <td className="truncate">{r.topic === null ? "—" : r.topic.join(" | ") || '""'}</td>}</tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

export function RunConfigCard({ settings, values, onChange }: { settings: RdiSettingsResponse | null; values: RdiValues; onChange: (k: string, v: unknown) => void }) {
  const fields = settings ? RUN_KEYS.map((k) => settings.schema.find((f) => f.key === k)).filter((f) => !!f) : [];
  return (
    <Card>
      <CardHeader title="Configurazione del giro" description="Dal profilo attivo (Modelli AI); le modifiche valgono solo per questo giro" />
      <CardContent className="space-y-3 py-4">
        {!settings ? <TableSkeleton rows={4} label="Caricamento della configurazione" /> : fields.map((f) => (
          <div key={f!.key} className="space-y-1">
            <label htmlFor={`rdi-${f!.key}`} className="text-sm font-medium">{f!.label}</label>
            <FieldControl f={f!} value={values[f!.key]} models={settings.models} onChange={(v) => onChange(f!.key, v)} />
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

export function RealDataCard({ checked, onChange }: { checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <Card><CardContent className="space-y-1 py-4">
      <div className="flex items-center gap-2">
        <input id="rdi-dati-reali" type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" checked={checked}
          aria-describedby="rdi-dati-reali-help" onChange={(e) => onChange(e.target.checked)} />
        <label htmlFor="rdi-dati-reali" className="text-sm font-medium">Dati reali (materiale della Banca d'Italia)</label>
      </div>
      <p id="rdi-dati-reali-help" className={`ml-6 ${typography.caption}`}>Blocca i deployment Global o non dichiarati</p>
    </CardContent></Card>
  );
}

export function DistributionCard({ t }: { t: RdiTablePreview | null }) {
  const d = distribution(t);
  return (
    <Card>
      <CardHeader title="Distribuzione nel training" />
      <CardContent className="space-y-2 py-4 text-sm">
        {!t ? <p className={typography.caption}>Disponibile dopo la lettura del training.</p> : <>
          {d.sentiment.map(([k, n, p]) => (
            <div key={k} className="space-y-0.5">
              <div className="flex justify-between text-xs"><span>{`${k} ${n} (${p}%)`}</span></div>
              <div className="h-1.5 rounded bg-muted"><div className="h-full rounded bg-primary" style={{ width: `${p}%` }} /></div>
            </div>
          ))}
          <p className={typography.caption}>{`Topic più frequenti: ${d.topics.map(([k, n]) => `${k} (${n})`).join(", ") || "—"} · senza topic: ${d.none}`}</p>
        </>}
      </CardContent>
    </Card>
  );
}

export function KitCard({ busy, onKit, onRehearsal }: { busy: boolean; onKit: (v: "A" | "B" | "C") => void; onRehearsal: () => void }) {
  return (
    <Card>
      <CardHeader title="Usa un kit di prova" description="File finti generati sul server, con il golden: per provare il percorso senza materiale della Banca" />
      <CardContent className="flex flex-wrap gap-2 py-4">
        {KITS.map((k) => <Button key={k.variant} size="sm" variant="outline" disabled={busy} onClick={() => onKit(k.variant)}>{k.label}</Button>)}
        <Button size="sm" variant="ghost" disabled={busy} onClick={onRehearsal}>Prova generale (A, B, C e Foundry spento)</Button>
      </CardContent>
    </Card>
  );
}

function trainInfo(p: RdiPreview | null): string | null {
  const t = p?.train;
  return t ? `${t.name} · ${t.righe} righe · testo «${t.colonne.text ?? "?"}», sentiment «${t.colonne.sentiment ?? "?"}», topic «${t.colonne.topic ?? "?"}»` : null;
}

/** Passo 1: file, quanto è stato capito, anteprima e colonne; a destra configurazione del giro, dati reali, distribuzione, kit. */
export function DataStepView({ draft, onChange, preview, previewBusy, settings, busy, onReread, onKit, onRehearsal }: {
  draft: Draft; onChange: (p: Partial<Draft>) => void; preview: RdiPreview | null; previewBusy: boolean;
  settings: RdiSettingsResponse | null; busy: boolean; onReread: () => void; onKit: (v: "A" | "B" | "C") => void; onRehearsal: () => void;
}) {
  const tax = preview?.taxonomy;
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
      <div className="space-y-4">
        <div className="grid gap-2">
          <FileSlot label="Training set" accept={ACCEPT_TABLE} file={draft.train} onFile={(f) => onChange({ train: f })} info={trainInfo(preview)} />
          <FileSlot label="Test set" accept={ACCEPT_TABLE} file={draft.test} onFile={(f) => onChange({ test: f })}
            info={preview?.test ? `${preview.test.name} · ${preview.test.righe} righe` : null} />
          <FileSlot label="Tassonomia (JSON)" accept=".json" file={draft.taxonomy} onFile={(f) => onChange({ taxonomy: f })}
            info={tax ? `${tax.topic} topic (${tax.macro_topic} macro-topic, ${tax.specificazioni} specificazioni), ${tax.con_propagazione} con propagazione` : null} />
          <FileSlot label="Golden (facoltativo, solo prove interne)" accept={ACCEPT_TABLE} file={draft.golden} onFile={(f) => onChange({ golden: f })} />
          <label className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-medium">Nome del giro (facoltativo)</span>
            <TextInput className="w-72" value={draft.label} placeholder="es. Prova 17/12 – dataset Banca" onChange={(e) => onChange({ label: e.target.value })} />
          </label>
        </div>
        {!draft.train || !draft.test || !draft.taxonomy ? (
          <EmptyState title="Carica training, test e tassonomia" description="CSV (separatore ; , o tab, qualunque codifica), Excel o JSON: le colonne si riconoscono da sole e qui sotto si possono correggere." />
        ) : previewBusy && !preview ? <TableSkeleton rows={6} label="Lettura dei file" /> : preview && <>
          {preview.errors.map((e) => <InlineMessage key={e} tone="error">{e}</InlineMessage>)}
          {preview.train && <PreviewCard title="Training" t={preview.train} roles={["id", "text", "sentiment", "topic"]} cols={draft.trainCols}
            onCol={(r, c) => onChange({ trainCols: { ...draft.trainCols, [r]: c }, colsTouched: true })} />}
          {preview.test && <PreviewCard title="Test" t={preview.test} roles={["id", "text"]} cols={draft.testCols}
            onCol={(r, c) => onChange({ testCols: { ...draft.testCols, [r]: c }, colsTouched: true })} />}
          {draft.colsTouched && <Button size="sm" variant="outline" disabled={previewBusy} onClick={onReread}>Rileggi con queste colonne</Button>}
        </>}
      </div>
      <div className="space-y-4">
        <RunConfigCard settings={settings} values={draft.opts} onChange={(k, v) => onChange({ opts: { ...draft.opts, [k]: v as string } })} />
        <RealDataCard checked={draft.realData} onChange={(v) => onChange({ realData: v })} />
        <DistributionCard t={preview?.train ?? null} />
        <KitCard busy={busy} onKit={onKit} onRehearsal={onRehearsal} />
      </div>
    </div>
  );
}

/** Passo 1 di un giro già avviato: cosa è stato usato (sola lettura). */
export function DataSummary({ run }: { run: RdiRun }) {
  const c = run.config ?? {};
  const rows: [string, string][] = [
    ["Training", run.files.train], ["Test", run.files.test], ["Tassonomia", run.files.taxonomy],
    ["Golden", run.files.golden ?? "—"], ["Profilo", run.profile ?? "—"],
    ["Motori", `sentiment ${String(c.sentiment_engine ?? run.engines.sentiment_engine ?? "—")}, topic ${String(c.topic_engine ?? run.engines.topic_engine ?? "—")}`],
    ["Modello linguistico", String(c.llm_model || run.engines.llm_model || "nessuno")],
    ["Embedding", String(c.embedding_model || run.engines.embedding_model || "solo TF-IDF")],
    ["Dati reali", run.real_data ? "sì: solo deployment in zona UE" : "no"],
  ];
  return (
    <Card>
      <CardHeader title="Dati e configurazione del giro" description="Il giro usa i file e la configurazione congelati all'avvio" />
      <CardContent className="py-4">
        <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[180px_minmax(0,1fr)]">
          {rows.map(([k, v]) => <Fragment key={k}><dt className={typography.label}>{k}</dt><dd>{v}</dd></Fragment>)}
        </dl>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run && npx tsc --noEmit -p .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/reptech/rdi/run/DataStep.tsx frontend/src/components/reptech/rdi/run/data.test.tsx
git commit -m "feat(rdi-ui): passo Dati con file, anteprima di 6 righe, configurazione del giro e kit di prova"
```

---

## Task 23: Frontend — coda dei casi, elementi per valutare, decisione [17]

**Files:**
- Create: `frontend/src/components/reptech/rdi/run/ReviewQueue.tsx`, `EvidencePanel.tsx`, `DecisionPanel.tsx`
- Test: `frontend/src/components/reptech/rdi/run/review.test.tsx`

- [ ] **Step 1: Test che falliscono** — creare `frontend/src/components/reptech/rdi/run/review.test.tsx`:

```tsx
import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { DecisionPanel } from "./DecisionPanel";
import { EvidencePanel } from "./EvidencePanel";
import { ReviewQueue } from "./ReviewQueue";
import { review, sentimentCase, tmCase, topicCase } from "./testFixtures";

const noop = () => {};

describe("coda dei casi", () => {
  it("filtri con conteggi, incertezza, disaccordo e stato", () => {
    const cs = review().cases;
    const html = renderToStaticMarkup(<ReviewQueue cases={cs} filter="todo" onFilter={noop} selected="p4" onSelect={noop} />);
    expect(html).toContain("Da rivedere (2)");
    expect(html).toContain("Disaccordo (2)");
    expect(html).toContain("Rivisti (1)");
    expect(html).toContain("#p4");
    expect(html).not.toContain("#p5");                                   // già rivisto: fuori dal filtro
    expect(html).toContain("incertezza 92%");
    expect(html).toContain("disaccordo");
    expect(html).toContain('aria-current="true"');
    const rev = renderToStaticMarkup(<ReviewQueue cases={cs} filter="reviewed" onFilter={noop} selected={null} onSelect={noop} />);
    expect(rev).toContain("corretto");
  });
});

describe("elementi per valutare", () => {
  it("sentiment: probabilità locali, margine, verdetto e motivazione dell'LLM, simili", () => {
    const html = renderToStaticMarkup(<EvidencePanel task="sentiment" c={sentimentCase()} names={{}} />);
    expect(html).toContain("Il mutuo? Una favola, come no.");
    expect(html).toContain("Probabilità del modello locale");
    expect(html).toContain("positivo 46%");
    expect(html).toContain("Margine fra le prime due classi: 0,08");
    expect(html).toContain("Verdetto dell&#x27;LLM: negativo");
    expect(html).toContain("Motivazione dell&#x27;LLM: Tono ironico sul mutuo");
    expect(html).toContain("Che favola la banca");
    expect(html).toContain("Decisione del modello: positivo");
  });
  it("topic: candidati con soglia, topic dell'LLM, ereditati; motivazione assente dichiarata", () => {
    const html = renderToStaticMarkup(<EvidencePanel task="topic" c={topicCase()} names={{}} />);
    expect(html).toContain("Surroga");
    expect(html).toContain("52%");
    expect(html).toContain("soglia 50%");
    expect(html).toContain("Topic indicati dall&#x27;LLM: Surroga");
    expect(html).toContain("Aggiunti dalla tassonomia (parent_is_a): Mutui");
    expect(html).toContain("Motivazione dell&#x27;LLM non disponibile");
  });
  it("topic modeling: topic assegnato, topic vicini, post rappresentativi", () => {
    const html = renderToStaticMarkup(<EvidencePanel task="topic_modeling" c={tmCase()} names={{}} />);
    expect(html).toContain("-1 · outlier");
    expect(html).toContain("3 · Filiali e orari");
    expect(html).toContain("similarità 0,41");
    expect(html).toContain("Orari della filiale ridotti");
  });
});

describe("decisione", () => {
  it("sentiment: tasti 1/2/3, scelta corrente, motivazione, conferma e salta", () => {
    const html = renderToStaticMarkup(<DecisionPanel task="sentiment" c={sentimentCase()} options={review().options} value="negativo"
      highlight={0} note="" names={{}} busy={false} error={null} onValue={noop} onNote={noop} onConfirm={noop} onSkip={noop} onRestore={noop} />);
    expect(html).toContain("1 Negativo");
    expect(html).toContain("3 Positivo");
    expect(html).toMatch(/aria-pressed="true"[^>]*>1 Negativo/);
    expect(html).toContain("Motivazione (facoltativa, va nel registro)");
    expect(html).toContain("Conferma e prosegui (Invio)");
    expect(html).toContain("Salta (S)");
    expect(html).not.toContain("Ripristina il modello");
  });
  it("topic: caselle con evidenziazione e limite di 5; ripristino se già deciso", () => {
    const opts = [{ value: "Mutui", label: "Mutui", parent: null }, { value: "Surroga", label: "Surroga", parent: "Mutui", propagate: true },
      { value: "Carte", label: "Carte", parent: null }];
    const c = topicCase({ decision: { value: ["Carte"], confirmed_model: false, note: "x", user: "a@b.it", created_at: null } });
    const html = renderToStaticMarkup(<DecisionPanel task="topic" c={c} options={opts} value={["Carte"]} highlight={1} note="x"
      names={{}} busy={false} error={null} onValue={noop} onNote={noop} onConfirm={noop} onSkip={noop} onRestore={noop} />);
    expect((html.match(/role="checkbox"/g) ?? []).length).toBe(3);
    expect(html).toMatch(/aria-checked="true"[^>]*><span[^>]*><\/span>Carte</);
    expect(html).toContain("1/5 topic");
    expect(html).toContain('data-highlight="true"');
    expect(html).toContain("Ripristina il modello");
    expect(html).toContain("Decisione salvata: Carte (a@b.it)");
  });
  it("topic modeling: scelta singola con -1", () => {
    const opts = [{ value: 3, label: "3 · Filiali e orari" }, { value: -1, label: "-1 · outlier" }];
    const html = renderToStaticMarkup(<DecisionPanel task="topic_modeling" c={tmCase()} options={opts} value={-1} highlight={0} note=""
      names={{}} busy={false} error="Topic 9 non presente" onValue={noop} onNote={noop} onConfirm={noop} onSkip={noop} onRestore={noop} />);
    expect((html.match(/role="radio"/g) ?? []).length).toBe(2);
    expect(html).toContain("Topic 9 non presente");
    expect(html).toContain("- outlier");
  });
});
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run/review.test.tsx`
Expected: FAIL (moduli inesistenti).

- [ ] **Step 3: `ReviewQueue.tsx`**

```tsx
import type { RdiCase } from "@/api";
import { Button, StatusBadge, typography } from "@/design-system";
import { cn } from "@/lib/utils";
import { pct } from "./format";
import { FILTER_LABEL, type Filter, filterCases } from "./reviewKeys";

/** Elenco dei casi incerti (dal più incerto) con i filtri «Da rivedere», «Disaccordo», «Rivisti». */
export function ReviewQueue({ cases, filter, onFilter, selected, onSelect }: {
  cases: RdiCase[]; filter: Filter; onFilter: (f: Filter) => void; selected: string | null; onSelect: (id: string) => void;
}) {
  const shown = filterCases(cases, filter);
  return (
    <div className="flex min-h-0 flex-col gap-2">
      <div className="flex flex-wrap gap-1" role="group" aria-label="Filtro dei casi">
        {(Object.keys(FILTER_LABEL) as Filter[]).map((f) => (
          <Button key={f} size="sm" variant={f === filter ? "default" : "outline"} aria-pressed={f === filter} onClick={() => onFilter(f)}>
            {`${FILTER_LABEL[f]} (${filterCases(cases, f).length})`}
          </Button>
        ))}
      </div>
      {shown.length === 0 ? <p className={typography.caption}>Nessun caso con questo filtro.</p> : (
        <ul className="max-h-[65vh] divide-y overflow-y-auto rounded-md border" aria-label="Casi incerti">
          {shown.map((c) => (
            <li key={c.post_id}>
              <button type="button" aria-current={c.post_id === selected ? "true" : undefined} onClick={() => onSelect(c.post_id)}
                className={cn("w-full px-3 py-2 text-left text-sm hover:bg-accent", c.post_id === selected && "bg-accent")}>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{`#${c.post_id}`}</span>
                  <span className={typography.caption}>{`incertezza ${pct(c.uncertainty)}`}</span>
                </div>
                <p className="truncate text-muted-foreground">{c.text}</p>
                <div className="mt-1 flex flex-wrap gap-1">
                  {c.disagreement && <StatusBadge variant="warning">disaccordo</StatusBadge>}
                  {c.decision && <StatusBadge variant={c.decision.confirmed_model ? "success" : "info"}>
                    {c.decision.confirmed_model ? "confermato" : "corretto"}</StatusBadge>}
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
```

- [ ] **Step 4: `EvidencePanel.tsx`**

```tsx
import type { RdiCase, RdiSentimentEvidence, RdiSimilar, RdiTask, RdiTmEvidence, RdiTmRef, RdiTopicEvidence } from "@/api";
import { Card, CardContent, CardHeader, typography } from "@/design-system";
import { fmtValue, num, pct } from "./format";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="space-y-1"><h4 className={typography.label}>{title}</h4>{children}</section>;
}
function Rationale({ text }: { text: string | null }) {
  return <p className="text-sm">{text ? `Motivazione dell'LLM: ${text}` : "Motivazione dell'LLM non disponibile"}</p>;
}
function Similar({ items }: { items: RdiSimilar[] }) {
  if (!items.length) return null;
  return (
    <Section title="Post simili del training">
      <ul className="space-y-1 text-sm">
        {items.map((s, i) => (
          <li key={i} className="rounded border px-2 py-1">
            <span className={typography.caption}>{`${Array.isArray(s.label) ? s.label.join(" | ") || "nessun topic" : s.label} · similarità ${num(s.similarity)}`}</span>
            <p className="truncate">{s.text}</p>
          </li>
        ))}
      </ul>
    </Section>
  );
}
function Bar({ label, p, mark }: { label: string; p: number; mark?: number | null }) {
  return (
    <div className="space-y-0.5">
      <div className="text-xs">{`${label} ${pct(p)}${mark != null ? ` · soglia ${pct(mark)}` : ""}`}</div>
      <div className="relative h-1.5 rounded bg-muted">
        <div className="h-full rounded bg-primary" style={{ width: `${Math.round(p * 100)}%` }} />
        {mark != null && <div className="absolute top-[-2px] h-2.5 w-px bg-foreground" style={{ left: `${Math.round(mark * 100)}%` }} aria-hidden="true" />}
      </div>
    </div>
  );
}

function SentimentEvidence({ e }: { e: RdiSentimentEvidence }) {
  return <>
    <Section title="Probabilità del modello locale">
      {Object.entries(e.probabilities).map(([k, v]) => <Bar key={k} label={k} p={v} />)}
      {e.margin !== null && <p className={typography.caption}>{`Margine fra le prime due classi: ${num(e.margin)}`}</p>}
    </Section>
    <Section title="Modello linguistico">
      <p className="text-sm">{e.llm ? `Verdetto dell'LLM: ${e.llm.label}` : "Nessun verdetto dell'LLM per questo post"}</p>
      <Rationale text={e.rationale} />
    </Section>
    <Similar items={e.similar} />
  </>;
}

function TopicEvidence({ e }: { e: RdiTopicEvidence }) {
  return <>
    <Section title="Topic candidati (probabilità del modello locale e soglia)">
      {e.candidates.map((c) => c.probability === null
        ? <p key={c.topic} className="text-xs">{`${c.topic}: scelto dall'LLM`}</p>
        : <Bar key={c.topic} label={c.topic} p={c.probability} mark={c.threshold} />)}
    </Section>
    <Section title="Modello linguistico">
      <p className="text-sm">{e.llm_topics ? `Topic indicati dall'LLM: ${e.llm_topics.join(" | ") || "nessuno"}` : "Nessuna indicazione dell'LLM per questo post"}</p>
      <Rationale text={e.rationale} />
    </Section>
    {e.inherited.length > 0 && <p className={typography.caption}>{`Aggiunti dalla tassonomia (parent_is_a): ${e.inherited.join(", ")}`}</p>}
    <Similar items={e.similar} />
  </>;
}

const ref = (t: RdiTmRef) => `${t.id === -1 ? "-1 · outlier" : `${t.id} · ${t.name}`}${t.similarity !== null ? ` · similarità ${num(t.similarity)}` : ""}`;
function TmEvidence({ e }: { e: RdiTmEvidence }) {
  return <>
    <Section title="Topic assegnato">
      <p className="text-sm">{ref(e.topic)}</p>
      {e.topic.keywords.length > 0 && <p className={typography.caption}>{`Parole chiave: ${e.topic.keywords.join(", ")}`}</p>}
    </Section>
    <Section title="Topic più vicini">
      <ul className="space-y-1 text-sm">{e.nearest.map((t) => (
        <li key={t.id}>{ref(t)}<span className={`block ${typography.caption}`}>{t.keywords.join(", ")}</span></li>))}</ul>
    </Section>
    {e.representatives.length > 0 && <Section title="Post rappresentativi del topic proposto">
      <ul className="space-y-1 text-sm">{e.representatives.map((r) => <li key={r.post_id} className="truncate">{`#${r.post_id} ${r.text}`}</li>)}</ul>
    </Section>}
  </>;
}

/** Post ed elementi per valutare; il contenuto dipende dal task. */
export function EvidencePanel({ task, c, names }: { task: RdiTask; c: RdiCase; names: Record<string, string> }) {
  return (
    <Card>
      <CardHeader title={`Post #${c.post_id}`} description={`Motivi: ${c.reasons.join(", ")} · incertezza ${pct(c.uncertainty)}`} />
      <CardContent className="space-y-4 py-4">
        <blockquote className="whitespace-pre-wrap border-l-2 border-primary pl-3 text-sm">{c.text}</blockquote>
        <p className={typography.caption}>{`Decisione del modello: ${fmtValue(task, c.model, names)}`}</p>
        {task === "sentiment" && <SentimentEvidence e={c.evidence as RdiSentimentEvidence} />}
        {task === "topic" && <TopicEvidence e={c.evidence as RdiTopicEvidence} />}
        {task === "topic_modeling" && <TmEvidence e={c.evidence as RdiTmEvidence} />}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 5: `DecisionPanel.tsx`**

```tsx
import type { RdiCase, RdiOption, RdiTask, RdiValue } from "@/api";
import { Button, Card, CardContent, CardHeader, InlineMessage, TextInput, typography } from "@/design-system";
import { cn } from "@/lib/utils";
import { fmtValue } from "./format";
import { MAX_TOPICS, toggleTopic } from "./reviewKeys";

const HELP: Record<RdiTask, string> = {
  sentiment: "Tasti: 1 Negativo · 2 Neutro · 3 Positivo · ↑↓ caso · Invio conferma · S salta",
  topic: "Tasti: ↑↓ topic · spazio attiva/disattiva · Invio conferma · S salta",
  topic_modeling: "Tasti: ↑↓ topic · spazio sceglie · - outlier · Invio conferma · S salta",
};
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** Scelta del valore, motivazione facoltativa; ogni conferma si salva subito. */
export function DecisionPanel({ task, c, options, value, highlight, note, names, busy, error, onValue, onNote, onConfirm, onSkip, onRestore }: {
  task: RdiTask; c: RdiCase; options: RdiOption[]; value: RdiValue; highlight: number; note: string; names: Record<string, string>;
  busy: boolean; error: string | null; onValue: (v: RdiValue) => void; onNote: (s: string) => void;
  onConfirm: () => void; onSkip: () => void; onRestore: () => void;
}) {
  const selected = Array.isArray(value) ? value : [];
  return (
    <Card>
      <CardHeader title="Decisione" description={`Modello: ${fmtValue(task, c.model, names)}`} />
      <CardContent className="space-y-3 py-4">
        {task === "sentiment" && (
          <div className="flex flex-wrap gap-2" role="group" aria-label="Sentiment">
            {options.map((o, i) => (
              <Button key={String(o.value)} variant={value === o.value ? "default" : "outline"} aria-pressed={value === o.value}
                onClick={() => onValue(o.value)}>{`${i + 1} ${cap(o.label)}`}</Button>
            ))}
          </div>
        )}
        {task === "topic" && (
          <div className="space-y-1">
            <p className={typography.caption}>{`${selected.length}/${MAX_TOPICS} topic`}</p>
            <ul className="max-h-72 overflow-y-auto rounded-md border" role="group" aria-label="Topic">
              {options.map((o, i) => {
                const on = selected.includes(String(o.value));
                return (
                  <li key={String(o.value)}>
                    <button type="button" role="checkbox" aria-checked={on} data-highlight={i === highlight ? "true" : undefined}
                      onClick={() => onValue(toggleTopic(selected, String(o.value)))}
                      className={cn("flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm", o.parent && "pl-8",
                        i === highlight && "ring-1 ring-inset ring-primary", on && "bg-accent")}>
                      <span className={cn("h-3.5 w-3.5 rounded-sm border", on && "border-primary bg-primary")} aria-hidden="true" />
                      {o.parent ? `${o.label} (di ${o.parent}${o.propagate ? ", propaga" : ""})` : o.label}
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
        {task === "topic_modeling" && (
          <ul className="max-h-72 overflow-y-auto rounded-md border" role="radiogroup" aria-label="Topic del topic modeling">
            {options.map((o, i) => (
              <li key={String(o.value)}>
                <button type="button" role="radio" aria-checked={value === o.value} data-highlight={i === highlight ? "true" : undefined}
                  onClick={() => onValue(o.value)}
                  className={cn("w-full px-3 py-1.5 text-left text-sm", i === highlight && "ring-1 ring-inset ring-primary", value === o.value && "bg-accent")}>
                  {o.label}
                </button>
              </li>
            ))}
          </ul>
        )}
        <TextInput id="rdi-review-note" aria-label="Motivazione" placeholder="Motivazione (facoltativa, va nel registro)" value={note}
          onChange={(e) => onNote(e.target.value)} />
        {c.decision && <p className={typography.caption}>{`Decisione salvata: ${fmtValue(task, c.decision.value, names)}${c.decision.user ? ` (${c.decision.user})` : ""}`}</p>}
        {error && <InlineMessage tone="error">{error}</InlineMessage>}
        <div className="flex flex-wrap items-center gap-2">
          <Button disabled={busy} onClick={onConfirm}>Conferma e prosegui (Invio)</Button>
          <Button variant="outline" disabled={busy} onClick={onSkip}>Salta (S)</Button>
          {c.decision && <Button variant="ghost" disabled={busy} onClick={onRestore}>Ripristina il modello</Button>}
        </div>
        <p className={typography.caption}>{HELP[task]}</p>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 6: Eseguire, deve passare**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run && npx tsc --noEmit -p .`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/components/reptech/rdi/run/ReviewQueue.tsx frontend/src/components/reptech/rdi/run/EvidencePanel.tsx frontend/src/components/reptech/rdi/run/DecisionPanel.tsx frontend/src/components/reptech/rdi/run/review.test.tsx
git commit -m "feat(rdi-ui): coda dei casi incerti, elementi per valutare e pannello di decisione"
```

---

## Task 24: Frontend — passo 3 «Revisione» con tastiera [17]

**Files:**
- Create: `frontend/src/components/reptech/rdi/run/ReviewStep.tsx`
- Test: `frontend/src/components/reptech/rdi/run/review.test.tsx`

- [ ] **Step 1: Test che falliscono** — in `frontend/src/components/reptech/rdi/run/review.test.tsx` aggiungere in testa gli import
`import { ReviewView, namesFromOptions, reviewTabs } from "./ReviewStep";` e `counts` all'import da `./testFixtures`
(`import { counts, review, sentimentCase, tmCase, topicCase } from "./testFixtures";`), poi in fondo:

```tsx
const baseView = {
  task: "sentiment" as const, onTask: noop, filter: "todo" as const, onFilter: noop, selectedId: "p4", onSelect: noop,
  value: "negativo", highlight: 0, note: "", busy: false, error: null, loadError: null, onRetry: noop,
  onValue: noop, onNote: noop, onConfirm: noop, onSkip: noop, onRestore: noop,
};

describe("passo Revisione", () => {
  it("schede con «rivisti / da rivedere», criterio, coda e caso corrente", () => {
    expect(reviewTabs(counts()).map((t) => [t.key, t.label, t.badge])).toEqual([
      ["sentiment", "Sentiment", "1/3"], ["topic", "Topic", "0/2"], ["topic_modeling", "Topic modeling", "0/1"]]);
    const html = renderToStaticMarkup(<ReviewView {...baseView} review={review()} />);
    expect(html).toContain('role="tablist"');
    expect(html).toContain("Criterio: margine fra le due classi più probabili sotto 0.15");
    expect(html).toContain("#p4");
    expect(html).toContain("Conferma e prosegui (Invio)");
  });
  it("giro vecchio, nessun caso, caricamento, errore", () => {
    const old = renderToStaticMarkup(<ReviewView {...baseView} review={review({ available: false, cases: [],
      message: "Questo giro è stato eseguito prima della revisione dei casi incerti: rilancialo per poter rivedere i casi" })} />);
    expect(old).toContain("rilancialo");
    expect(renderToStaticMarkup(<ReviewView {...baseView} review={review({ cases: [], found: 0 })} />)).toContain("Nessun caso incerto per questo task");
    expect(renderToStaticMarkup(<ReviewView {...baseView} review={null} />)).toContain("Caricamento dei casi");
    expect(renderToStaticMarkup(<ReviewView {...baseView} review={null} loadError="rete" />)).toContain("rete");
  });
  it("tutti rivisti nel filtro: i non rivisti restano come deciso dal modello", () => {
    const html = renderToStaticMarkup(<ReviewView {...baseView} selectedId={null} review={review()} />);
    expect(html).toContain("restano come deciso dal modello");
  });
  it("nomi dei topic del topic modeling dalle opzioni", () => {
    expect(namesFromOptions([{ value: 3, label: "3 · Filiali e orari" }, { value: -1, label: "-1 · outlier" }])).toEqual({ "3": "Filiali e orari" });
  });
});
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run/review.test.tsx`
Expected: FAIL (`./ReviewStep` inesistente).

- [ ] **Step 3: Implementazione** — creare `frontend/src/components/reptech/rdi/run/ReviewStep.tsx`:

```tsx
import { useCallback, useEffect, useState } from "react";
import type { RdiCounts, RdiOption, RdiReview, RdiTask, RdiValue } from "@/api";
import { deleteRdiDecision, getRdiReview, saveRdiDecision } from "@/api";
import { EmptyState, ErrorBlock, TableSkeleton, UnderlineTabPanel, UnderlineTabs, typography, type UnderlineTabItem } from "@/design-system";
import { DecisionPanel } from "./DecisionPanel";
import { EvidencePanel } from "./EvidencePanel";
import { ReviewQueue } from "./ReviewQueue";
import { TASKS, TASK_LABEL } from "./format";
import { type Filter, afterConfirm, filterCases, keyAction, nextCase, toggleTopic } from "./reviewKeys";

const msg = (e: unknown) => String((e as Error)?.message ?? e);

export function reviewTabs(counts: RdiCounts | null | undefined): UnderlineTabItem<RdiTask>[] {
  return TASKS.map((t) => ({ key: t, label: TASK_LABEL[t], badge: counts ? `${counts[t].reviewed}/${counts[t].cases}` : undefined }));
}
/** id → nome dei topic del topic modeling, dalle etichette «id · nome» delle opzioni. */
export function namesFromOptions(options: RdiOption[]): Record<string, string> {
  return Object.fromEntries(options.filter((o) => typeof o.value === "number" && o.value !== -1)
    .map((o) => [String(o.value), o.label.split(" · ").slice(1).join(" · ")]));
}

export interface ReviewViewProps {
  task: RdiTask; onTask: (t: RdiTask) => void; review: RdiReview | null; loadError: string | null; onRetry: () => void;
  filter: Filter; onFilter: (f: Filter) => void; selectedId: string | null; onSelect: (id: string) => void;
  value: RdiValue; highlight: number; note: string; busy: boolean; error: string | null;
  onValue: (v: RdiValue) => void; onNote: (s: string) => void; onConfirm: () => void; onSkip: () => void; onRestore: () => void;
}

export function ReviewView(p: ReviewViewProps) {
  const r = p.review;
  const current = r?.cases.find((c) => c.post_id === p.selectedId) ?? null;
  const names = r ? namesFromOptions(r.options) : {};
  let body: React.ReactNode;
  if (p.loadError) body = <ErrorBlock message={p.loadError} onRetry={p.onRetry} />;
  else if (!r) body = <TableSkeleton rows={6} label="Caricamento dei casi" />;
  else if (!r.available) body = <EmptyState title="Giro eseguito prima della revisione" description={r.message ?? ""} />;
  else if (!r.cases.length) body = <EmptyState title="Nessun caso incerto per questo task" description={`Criterio: ${r.criterion}`} />;
  else body = (
    <div className="space-y-3">
      <p className={typography.caption}>{`Criterio: ${r.criterion} · ${r.found} casi trovati${r.found > r.cases.length ? `, mostrati i ${r.cases.length} più incerti` : ""}`}</p>
      {r.message && <p className={typography.caption}>{r.message}</p>}
      <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
        <ReviewQueue cases={r.cases} filter={p.filter} onFilter={p.onFilter} selected={p.selectedId} onSelect={p.onSelect} />
        {current ? (
          <div className="space-y-4">
            <EvidencePanel task={p.task} c={current} names={names} />
            <DecisionPanel task={p.task} c={current} options={r.options} value={p.value} highlight={p.highlight} note={p.note} names={names}
              busy={p.busy} error={p.error} onValue={p.onValue} onNote={p.onNote} onConfirm={p.onConfirm} onSkip={p.onSkip} onRestore={p.onRestore} />
          </div>
        ) : <EmptyState title="Nessun caso aperto" description="Scegli un caso dall'elenco. I casi non rivisti restano come deciso dal modello." />}
      </div>
    </div>
  );
  return (
    <div className="space-y-4">
      <UnderlineTabs value={p.task} onChange={p.onTask} tabs={reviewTabs(r?.counts)} ariaLabel="Task da rivedere" idPrefix="rdi-review" />
      <UnderlineTabPanel idPrefix="rdi-review" value={p.task}>{body}</UnderlineTabPanel>
    </div>
  );
}

/** Passo 3: carica i casi del task, tiene il caso corrente e la scelta, gestisce la tastiera. */
export function ReviewStep({ runId, initialTask, initialPost }: { runId: number; initialTask?: RdiTask; initialPost?: string }) {
  const [task, setTask] = useState<RdiTask>(initialTask ?? "sentiment");
  const [review, setReview] = useState<RdiReview | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>(initialPost ? "reviewed" : "todo");
  const [selected, setSelected] = useState<string | null>(initialPost ?? null);
  const [value, setValue] = useState<RdiValue>("");
  const [highlight, setHighlight] = useState(0);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  const load = useCallback(() => getRdiReview(runId, task).then((r) => { setReview(r); setLoadError(null); return r; }), [runId, task]);
  useEffect(() => {
    setReview(null);
    load().then((r) => setSelected((cur) => (cur && r.cases.some((c) => c.post_id === cur) ? cur
      : (filterCases(r.cases, "todo")[0] ?? r.cases[0])?.post_id ?? null)))
      .catch((e) => setLoadError(msg(e)));
  }, [load, reload]);

  const current = review?.cases.find((c) => c.post_id === selected) ?? null;
  useEffect(() => {
    if (!current) return;
    setValue(current.decision?.value ?? current.model);
    setNote(current.decision?.note ?? "");
    setHighlight(0);
    setError(null);
  }, [current?.post_id, current?.decision?.created_at]);       // eslint-disable-line react-hooks/exhaustive-deps

  const confirm = () => {
    if (!current || busy) return;
    const id = current.post_id;
    setBusy(true); setError(null);
    saveRdiDecision(runId, task, id, value, note).then(() => load())
      .then((r) => setSelected(afterConfirm(r.cases, id) ?? id))
      .catch((e) => setError(msg(e))).finally(() => setBusy(false));
  };
  const skip = () => setSelected((s) => nextCase(filterCases(review?.cases ?? [], filter), s, 1));
  const restore = () => {
    if (!current) return;
    setBusy(true); setError(null);
    deleteRdiDecision(runId, task, current.post_id).then(() => load()).catch((e) => setError(msg(e))).finally(() => setBusy(false));
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      const inText = !!t && (["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName) || t.isContentEditable);
      const a = keyAction(task, e.key, { inText, mod: e.ctrlKey || e.metaKey || e.altKey });
      if (!a || !current || !review) return;
      e.preventDefault();
      if (a.type === "set") setValue(a.value);
      else if (a.type === "toggle") {
        const o = review.options[highlight];
        if (o) setValue((v) => (task === "topic" ? toggleTopic(Array.isArray(v) ? v : [], String(o.value)) : o.value));
      } else if (a.type === "move") setHighlight((h) => Math.min(review.options.length - 1, Math.max(0, h + a.delta)));
      else if (a.type === "case") setSelected((s) => nextCase(filterCases(review.cases, filter), s, a.delta));
      else if (a.type === "confirm") confirm();
      else skip();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <ReviewView task={task} onTask={(t) => { setTask(t); setSelected(null); setFilter("todo"); }} review={review} loadError={loadError}
      onRetry={() => setReload((x) => x + 1)} filter={filter} onFilter={setFilter} selectedId={selected} onSelect={setSelected}
      value={value} highlight={highlight} note={note} busy={busy} error={error} onValue={setValue} onNote={setNote}
      onConfirm={confirm} onSkip={skip} onRestore={restore} />
  );
}
```

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run && npx tsc --noEmit -p .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/reptech/rdi/run/ReviewStep.tsx frontend/src/components/reptech/rdi/run/review.test.tsx
git commit -m "feat(rdi-ui): passo Revisione con schede, filtri, salvataggio immediato e scorciatoie"
```

---

## Task 25: Frontend — passo 4 «Consegna» con scelta della versione [17]

**Files:**
- Create: `frontend/src/components/reptech/rdi/run/DeliveryStep.tsx`
- Test: `frontend/src/components/reptech/rdi/run/delivery.test.tsx`

- [ ] **Step 1: Test che falliscono** — creare `frontend/src/components/reptech/rdi/run/delivery.test.tsx`:

```tsx
import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { RdiCorrectionRow } from "@/api";
import { DeliveryView, VersionToggle } from "./DeliveryStep";
import { delivery } from "./testFixtures";

const noop = () => {};
const ROW: RdiCorrectionRow = { task: "sentiment", task_label: "Task 1 — sentiment", post_id: "p4", text: "Il mutuo? Una favola",
  model: "positivo", value: "negativo", model_label: "positivo", value_label: "negativo", note: "ironico", user: "a@b.it",
  created_at: "2026-12-17T10:00:00Z" };
const view = (over: Partial<Parameters<typeof DeliveryView>[0]> = {}) => renderToStaticMarkup(
  <DeliveryView delivery={delivery()} corrections={[ROW]} version="corrected" onVersion={noop} onDownload={noop}
    onBackToReview={noop} loadError={null} onRetry={noop} {...over} />);

describe("passo Consegna", () => {
  it("scelta della versione: due opzioni, una selezionata", () => {
    const html = renderToStaticMarkup(<VersionToggle version="model" onChange={noop} />);
    expect(html).toContain("Con correzioni");
    expect(html).toContain("Solo modello");
    expect(html).toMatch(/aria-checked="true"[^>]*>Solo modello/);
  });
  it("contatori per task, controlli §7 sulla versione, registro delle correzioni, file", () => {
    const html = view();
    expect(html).toContain("Controlli di formato (§7) sulla versione con correzioni");
    expect((html.match(/>OK</g) ?? []).length).toBe(3);
    expect(html).toContain("ironico");
    expect(html).toContain("Torna alla revisione");
    expect(html).toContain("predizioni_classificazione.csv");
    expect(html).toContain("metodologia.pdf");
    expect(html).toMatch(/Sentiment[\s\S]*>3<[\s\S]*>1<[\s\S]*>1</);
  });
  it("solo modello: niente registro, lo dice", () => {
    const html = view({ version: "model", delivery: delivery({ version: "model" }) });
    expect(html).toContain("sulla versione solo modello");
    expect(html).not.toContain("Torna alla revisione");
    expect(html).toContain("Output dei modelli senza interventi");
  });
  it("errori §7 e golden in evidenza", () => {
    const html = view({ delivery: delivery({ validation: [{ file: "predizioni_classificazione.csv", ok: false, errori: ["riga 3: topic sconosciuto"] }],
      golden: { sentiment_punti: 9.5, topic_punti: 8 } }) });
    expect(html).toContain("riga 3: topic sconosciuto");
    expect(html).toContain("Punteggio sul golden: sentiment 9,5/10 · topic 8/10");
  });
  it("giro vecchio: solo i file originali", () => {
    const html = view({ delivery: delivery({ available: false, message: "Questo giro è stato eseguito prima della revisione" }), corrections: [] });
    expect(html).toContain("Questo giro è stato eseguito prima della revisione");
    expect(html).not.toContain("Solo modello");
  });
});
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run/delivery.test.tsx`
Expected: FAIL (modulo inesistente).

- [ ] **Step 3: Implementazione** — creare `frontend/src/components/reptech/rdi/run/DeliveryStep.tsx`:

```tsx
import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import type { RdiCorrectionRow, RdiDelivery, RdiTask, RdiVersion } from "@/api";
import { downloadRdi, getRdiDelivery, listRdiCorrections } from "@/api";
import { Button, Card, CardContent, CardHeader, DataTable, ErrorBlock, InlineMessage, StatusBadge, TableSkeleton, typography,
  type DataTableColumn } from "@/design-system";
import { saveBlob } from "@/lib/reptechFormat";
import { cn } from "@/lib/utils";
import { DELIVERABLES, METHOD_PDF, TASKS, TASK_LABEL, fmtTime, num } from "./format";

const msg = (e: unknown) => String((e as Error)?.message ?? e);
const VERSION_LABEL: Record<RdiVersion, string> = { corrected: "Con correzioni", model: "Solo modello" };

export function VersionToggle({ version, onChange }: { version: RdiVersion; onChange: (v: RdiVersion) => void }) {
  return (
    <div className="inline-flex rounded-md border p-0.5" role="radiogroup" aria-label="Versione da consegnare">
      {(["corrected", "model"] as RdiVersion[]).map((v) => (
        <button key={v} type="button" role="radio" aria-checked={v === version} onClick={() => onChange(v)}
          className={cn("rounded px-3 py-1 text-sm", v === version ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-accent")}>
          {VERSION_LABEL[v]}
        </button>
      ))}
    </div>
  );
}

export interface DeliveryViewProps {
  delivery: RdiDelivery | null; corrections: RdiCorrectionRow[]; version: RdiVersion; onVersion: (v: RdiVersion) => void;
  onDownload: (file: string) => void; onBackToReview: (task: RdiTask, postId: string) => void; loadError: string | null; onRetry: () => void;
}

export function DeliveryView({ delivery: d, corrections, version, onVersion, onDownload, onBackToReview, loadError, onRetry }: DeliveryViewProps) {
  if (loadError) return <ErrorBlock message={loadError} onRetry={onRetry} />;
  if (!d) return <TableSkeleton rows={6} label="Preparazione della consegna" />;
  const counts = TASKS.map((t) => ({ task: t, ...d.counts[t] }));
  const countCols: DataTableColumn<(typeof counts)[number]>[] = [
    { key: "task", header: "Task", cell: (r) => TASK_LABEL[r.task] },
    { key: "cases", header: "Casi incerti", cell: (r) => r.cases, align: "right" },
    { key: "reviewed", header: "Rivisti", cell: (r) => r.reviewed, align: "right" },
    { key: "corrected", header: "Corretti", cell: (r) => r.corrected, align: "right" },
  ];
  const corrCols: DataTableColumn<RdiCorrectionRow>[] = [
    { key: "post", header: "Post", cell: (r) => <span title={r.text}>{`#${r.post_id}`}</span> },
    { key: "task", header: "Task", cell: (r) => TASK_LABEL[r.task] },
    { key: "model", header: "Modello", cell: (r) => r.model_label },
    { key: "value", header: "Correzione", cell: (r) => r.value_label },
    { key: "note", header: "Motivazione", cell: (r) => r.note ?? "—" },
    { key: "user", header: "Autore", cell: (r) => r.user ?? "—" },
    { key: "at", header: "Ora", cell: (r) => fmtTime(r.created_at) },
    { key: "go", header: "", cell: (r) => <Button size="sm" variant="ghost" onClick={() => onBackToReview(r.task, r.post_id)}>Torna alla revisione</Button> },
  ];
  const g = d.golden;
  return (
    <div className="space-y-6">
      {!d.available ? <InlineMessage tone="info">{`${d.message ?? ""} Si consegnano i file originali del giro.`}</InlineMessage> : (
        <div className="flex flex-wrap items-center gap-3">
          <VersionToggle version={version} onChange={onVersion} />
          <span className={typography.caption}>{version === "model"
            ? "Output dei modelli senza interventi: la metodologia lo dichiara."
            : "I file includono le decisioni della revisione; gli output dei modelli restano conservati."}</span>
        </div>
      )}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card><CardHeader title="Revisione per task" /><CardContent className="px-0 py-2">
          <DataTable columns={countCols} rows={counts} rowKey={(r) => r.task} caption="Casi incerti, rivisti e corretti per task" />
        </CardContent></Card>
        <Card>
          <CardHeader title={`Controlli di formato (§7) sulla versione ${version === "model" ? "solo modello" : "con correzioni"}`} />
          <CardContent className="space-y-2 py-4">
            {d.validation.map((v) => (
              <div key={v.file} className="flex items-start gap-2 text-sm">
                <StatusBadge variant={v.ok ? "success" : "danger"}>{v.ok ? "OK" : "Errori"}</StatusBadge>
                <div><div className="font-medium">{v.file}</div>{v.errori.length > 0 && <p className="text-neg">{v.errori.slice(0, 5).join("; ")}</p>}</div>
              </div>
            ))}
            {g && (g.errore ? <p className={typography.caption}>{g.errore}</p>
              : <p className="text-sm">{`Punteggio sul golden: sentiment ${num(g.sentiment_punti)}/10 · topic ${num(g.topic_punti)}/10`}</p>)}
          </CardContent>
        </Card>
      </div>
      {d.available && version === "corrected" && (
        <Card><CardHeader title="Registro delle correzioni" description="Finisce nella documentazione metodologica" />
          <CardContent className="px-0 py-2">
            {corrections.length ? <DataTable columns={corrCols} rows={corrections} rowKey={(r) => `${r.task}:${r.post_id}`} caption="Registro delle correzioni" />
              : <p className={cn(typography.caption, "px-5 py-3")}>Nessuna correzione: i casi rivisti sono stati confermati, oppure non ce ne sono.</p>}
          </CardContent></Card>
      )}
      <Card><CardHeader title="File da consegnare" description="Lo zip completo è nella barra in basso" />
        <CardContent className="divide-y py-2">
          {[...DELIVERABLES, METHOD_PDF].map((f) => (
            <div key={f} className="flex items-center justify-between gap-2 py-2 text-sm">
              <span>{f}</span>
              <Button size="sm" variant="outline" disabled={!d.files.includes(f)} onClick={() => onDownload(f)}><Download aria-hidden="true" /> Scarica</Button>
            </div>
          ))}
        </CardContent></Card>
    </div>
  );
}

/** Passo 4: consegna della versione scelta (controlli e registro si ricaricano al cambio di versione). */
export function DeliveryStep({ runId, version, onVersion, onBackToReview }: {
  runId: number; version: RdiVersion; onVersion: (v: RdiVersion) => void; onBackToReview: (task: RdiTask, postId: string) => void;
}) {
  const [d, setD] = useState<RdiDelivery | null>(null);
  const [rows, setRows] = useState<RdiCorrectionRow[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [dlErr, setDlErr] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let stop = false;
    setD(null); setErr(null);
    Promise.all([getRdiDelivery(runId, version), listRdiCorrections(runId)])
      .then(([x, r]) => { if (!stop) { setD(x); setRows(r); } }).catch((e) => !stop && setErr(msg(e)));
    return () => { stop = true; };
  }, [runId, version, reload]);
  const download = (file: string) => {
    setDlErr(null);
    downloadRdi(runId, file, version).then(({ blob, name }) => saveBlob(blob, name)).catch((e) => setDlErr(msg(e)));
  };
  return <>
    {dlErr && <InlineMessage tone="error" className="mb-4">{dlErr}</InlineMessage>}
    <DeliveryView delivery={d} corrections={rows} version={version} onVersion={onVersion} onDownload={download}
      onBackToReview={onBackToReview} loadError={err} onRetry={() => setReload((x) => x + 1)} />
  </>;
}
```

- [ ] **Step 4: Eseguire, deve passare**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run && npx tsc --noEmit -p .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/reptech/rdi/run/DeliveryStep.tsx frontend/src/components/reptech/rdi/run/delivery.test.tsx
git commit -m "feat(rdi-ui): passo Consegna con versione, controlli §7, registro e file"
```

---

## Task 26: Frontend — elenco dei giri, area di lavoro, collegamenti; via wizard e vista vecchia [17]

**Files:**
- Create: `frontend/src/components/reptech/rdi/run/Readiness.tsx`, `RunList.tsx`, `RunWorkspace.tsx`
- Modify (riscrittura): `frontend/src/components/reptech/rdi/RdiSection.tsx`
- Modify: `frontend/src/components/reptech/rdi/RdiRehearsal.tsx` (testi di `SCALETTA`)
- Delete: `frontend/src/components/reptech/rdi/RdiWizard.tsx`, `frontend/src/components/reptech/rdi/RdiRunView.tsx`
- Test: `frontend/src/components/reptech/rdi/run/list.test.tsx`

- [ ] **Step 1: Test che falliscono** — creare `frontend/src/components/reptech/rdi/run/list.test.tsx`:

```tsx
import { afterEach, describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { setNavIntent, takeNavIntent } from "@/lib/navIntent";
import { RdiSection } from "../RdiSection";
import { RunTable, goldenText } from "./RunList";
import { run } from "./testFixtures";

const noop = () => {};
afterEach(() => { takeNavIntent("rt-rdi"); });

describe("elenco dei giri", () => {
  it("stato, data, file, casi incerti, golden; «Riprova» solo per i giri falliti", () => {
    const html = renderToStaticMarkup(<RunTable runs={[run(), run({ id: 8, label: null, status: "failed", summary: null })]}
      onOpen={noop} onDelete={noop} onRetry={noop} />);
    expect(html).toContain("Prova 17/12 – dataset Banca");
    expect(html).toContain("Giro n. 8");
    expect(html).toContain("Completato");
    expect(html).toContain("Fallito");
    expect(html).toContain("training.xlsx · test.csv");
    expect(html).toContain("6 casi incerti");
    expect((html.match(/>Riprova</g) ?? []).length).toBe(1);
    expect(goldenText(run({ summary: { ...run().summary!, golden: { sentiment_punti: 10, topic_punti: 9.5 } } }))).toBe("S 10 · T 9,5");
    expect(goldenText(run())).toBe("—");
  });
  it("pagina d'arrivo: elenco con «Nuovo giro»", () => {
    const html = renderToStaticMarkup(<RdiSection />);
    expect(html).toContain("Classificazione testi");
    expect(html).toContain("Nuovo giro");
  });
  it("da Modelli AI («new»): si apre direttamente il nuovo giro al passo Dati", () => {
    setNavIntent("rt-rdi", "new");
    const html = renderToStaticMarkup(<RdiSection />);
    expect(html).toContain("Avvia elaborazione");
    expect(html).toContain("Carica training, test e tassonomia");
    expect(html).toContain('aria-current="step"');
  });
});
```

- [ ] **Step 2: Eseguire, deve fallire**

Run: `cd frontend && npx vitest run src/components/reptech/rdi/run/list.test.tsx`
Expected: FAIL (`./RunList` inesistente).

- [ ] **Step 3: `Readiness.tsx`** — creare `frontend/src/components/reptech/rdi/run/Readiness.tsx` spostando **senza modifiche** le funzioni `Light` e `RdiReadiness` dal vecchio `RdiSection.tsx` (righe 18-58), con gli import:

```tsx
import { useEffect, useState } from "react";
import { RdiStatus, getRdiStatus } from "@/api";
```

ed `export function RdiReadiness(...)` invariato.

- [ ] **Step 4: `RunList.tsx`**

```tsx
import { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import type { RdiRun } from "@/api";
import { deleteRdiRun, listRdiRuns, retryRdiRun } from "@/api";
import { Button, Card, CardContent, CardHeader, ConfirmDialog, DataTable, EmptyState, ErrorBlock, PageHeader, StatusBadge,
  TableSkeleton, typography, type DataTableColumn } from "@/design-system";
import { RdiRehearsal } from "../RdiRehearsal";
import { RdiReadiness } from "./Readiness";
import { ACTIVE, STATUS_LABEL, STATUS_VARIANT, fmtTime } from "./format";

const msg = (e: unknown) => String((e as Error)?.message ?? e);
const pts = (v?: number) => (v === undefined || v === null ? "—" : v.toLocaleString("it-IT", { maximumFractionDigits: 1 }));

export function goldenText(r: RdiRun): string {
  const g = r.summary?.golden;
  if (!g) return "—";
  return g.errore ? "golden non utilizzabile" : `S ${pts(g.sentiment_punti)} · T ${pts(g.topic_punti)}`;
}
const uncertain = (r: RdiRun) => {
  const v = r.summary?.revisione;
  return v ? `${Object.values(v).reduce<number>((a, b) => a + (b ?? 0), 0)} casi incerti` : "—";
};

export function RunTable({ runs, onOpen, onDelete, onRetry }: {
  runs: RdiRun[]; onOpen: (id: number) => void; onDelete: (r: RdiRun) => void; onRetry: (r: RdiRun) => void;
}) {
  const cols: DataTableColumn<RdiRun>[] = [
    { key: "name", header: "Giro", cell: (r) => <button type="button" className="text-left font-medium hover:underline" onClick={() => onOpen(r.id)}>
      {r.label || `Giro n. ${r.id}`}<span className={`block ${typography.caption}`}>{fmtTime(r.created_at)}</span></button> },
    { key: "status", header: "Stato", cell: (r) => <StatusBadge variant={STATUS_VARIANT[r.status]} dot={ACTIVE.includes(r.status)}>{STATUS_LABEL[r.status]}</StatusBadge> },
    { key: "files", header: "File", cell: (r) => `${r.files.train} · ${r.files.test}` },
    { key: "review", header: "Revisione", cell: uncertain },
    { key: "golden", header: "Golden", cell: goldenText },
    { key: "act", header: "", align: "right", cell: (r) => (
      <div className="flex justify-end gap-1">
        {(r.status === "failed" || r.status === "cancelled") && <Button size="sm" variant="outline" onClick={() => onRetry(r)}>Riprova</Button>}
        <Button size="sm" variant="outline" onClick={() => onOpen(r.id)}>Apri</Button>
        <Button size="sm" variant="ghost" disabled={r.status === "running" || r.status === "cancel_requested"} onClick={() => onDelete(r)}>Elimina</Button>
      </div>) },
  ];
  return <DataTable columns={cols} rows={runs} rowKey={(r) => String(r.id)} caption="Giri di classificazione" />;
}

/** Pagina d'arrivo: semafori, elenco dei giri, «Nuovo giro», prova generale e scaletta del giorno. */
export function RunListPage({ onOpen, onNew, onSettings }: { onOpen: (id: number) => void; onNew: () => void; onSettings?: () => void }) {
  const [runs, setRuns] = useState<RdiRun[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [toDelete, setToDelete] = useState<RdiRun | null>(null);
  const [busy, setBusy] = useState(false);
  const [actErr, setActErr] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = () => listRdiRuns().then((r) => {
      if (stop) return;
      setRuns(r); setErr(null);
      if (r.some((x) => ACTIVE.includes(x.status))) timer = setTimeout(load, 5000);
    }).catch((e) => !stop && setErr(msg(e)));
    load();
    return () => { stop = true; clearTimeout(timer); };
  }, [reload]);
  const del = () => {
    if (!toDelete) return;
    setBusy(true); setActErr(null);
    deleteRdiRun(toDelete.id).then(() => { setToDelete(null); setReload((x) => x + 1); })
      .catch((e) => setActErr(msg(e))).finally(() => setBusy(false));
  };
  const retry = (r: RdiRun) => retryRdiRun(r.id).then((n) => onOpen(n.id)).catch((e) => setErr(msg(e)));
  return (
    <div className="space-y-6">
      <PageHeader title="Classificazione testi"
        subtitle="Training etichettato, test e tassonomia: sentiment, topic e topic modeling, poi revisione dei casi incerti e consegna."
        actions={<>
          {onSettings && <Button variant="outline" onClick={onSettings}>Modelli AI</Button>}
          <Button onClick={onNew}><Plus aria-hidden="true" /> Nuovo giro</Button>
        </>} />
      <RdiReadiness reloadKey={reload} />
      <Card>
        <CardHeader title="Giri" description="I file della Banca restano nel sistema finché non elimini il giro" />
        <CardContent className="px-0 py-2">
          {err ? <ErrorBlock message={err} onRetry={() => setReload((x) => x + 1)} />
            : !runs ? <TableSkeleton rows={4} label="Caricamento dei giri" />
            : !runs.length ? <EmptyState title="Nessun giro" description="Carica training, test e tassonomia per il primo giro." action={<Button onClick={onNew}>Nuovo giro</Button>} />
            : <RunTable runs={runs} onOpen={onOpen} onDelete={setToDelete} onRetry={retry} />}
        </CardContent>
      </Card>
      <details className="rounded-md border bg-card px-5 py-3">
        <summary className="cursor-pointer text-sm font-medium">Prova generale e scaletta del giorno</summary>
        <div className="mt-3"><RdiRehearsal onOpen={onOpen} /></div>
      </details>
      <ConfirmDialog open={!!toDelete} title="Eliminare il giro?" confirmLabel="Elimina" danger busy={busy} error={actErr}
        onConfirm={del} onCancel={() => { setToDelete(null); setActErr(null); }}>
        File caricati, risultati e correzioni vengono cancellati.
      </ConfirmDialog>
    </div>
  );
}
```

- [ ] **Step 5: `RunWorkspace.tsx`**

```tsx
import { useEffect, useRef, useState } from "react";
import type { RdiPreview, RdiRun, RdiSettingsResponse, RdiTask, RdiVersion } from "@/api";
import { cancelRdiRun, downloadRdi, getRdiKit, getRdiRun, getRdiSettings, previewRdi, retryRdiRun, startRdiRehearsal, startRdiRun } from "@/api";
import { ErrorBlock, InlineMessage, TableSkeleton } from "@/design-system";
import { saveBlob } from "@/lib/reptechFormat";
import { BottomBar } from "./BottomBar";
import { DataStepView, DataSummary } from "./DataStep";
import { DeliveryStep } from "./DeliveryStep";
import { ProcessingView } from "./ProcessingStep";
import { ReviewStep } from "./ReviewStep";
import { RunHeader } from "./RunHeader";
import { type Draft, RUN_KEYS, buildOverrides, canStart, draftFiles, emptyDraft, kitDraft } from "./draft";
import { ACTIVE } from "./format";
import { type ActionId, type Step, bottomBar, initialStep, reachable } from "./steps";

const msg = (e: unknown) => String((e as Error)?.message ?? e);

/** Area di lavoro a tutta altezza: intestazione con stepper, area che scorre, barra in basso con soli pulsanti. */
export function RunWorkspace({ runId, onExit, onOpenRun }: { runId: number | null; onExit: () => void; onOpenRun: (id: number) => void }) {
  const [run, setRun] = useState<RdiRun | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [step, setStep] = useState<Step>(0);
  const placed = useRef(false);
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [preview, setPreview] = useState<RdiPreview | null>(null);
  const [previewBusy, setPreviewBusy] = useState(false);
  const [settings, setSettings] = useState<RdiSettingsResponse | null>(null);
  const [version, setVersion] = useState<RdiVersion>("corrected");
  const [target, setTarget] = useState<{ task: RdiTask; post: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {                                            // giro esistente: lettura e aggiornamento ogni 2 s
    if (runId === null) return;
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = () => getRdiRun(runId).then((r) => {
      if (stop) return;
      setRun(r); setLoadErr(null);
      if (!placed.current) { setStep(initialStep(r)); placed.current = true; }
      if (ACTIVE.includes(r.status)) timer = setTimeout(load, 2000);
    }).catch((e) => { if (!stop) { setLoadErr(msg(e)); timer = setTimeout(load, 5000); } });
    load();
    return () => { stop = true; clearTimeout(timer); };
  }, [runId]);

  useEffect(() => {                                            // orologio dell'intestazione e dell'elaborazione
    if (!run || !ACTIVE.includes(run.status)) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [run?.status]);                                           // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {                                            // nuovo giro: configurazione in uso
    if (runId !== null) return;
    getRdiSettings().then((s) => { setSettings(s); setDraft((d) => ({ ...d, opts: Object.fromEntries(RUN_KEYS.map((k) => [k, s.values[k]])) })); })
      .catch((e) => setErr(msg(e)));
  }, [runId]);

  const readPreview = (useCols: boolean) => {
    const f = draftFiles(draft);
    if (!f) return;
    setPreviewBusy(true); setErr(null);
    previewRdi(f, useCols ? draft.trainCols : undefined, useCols ? draft.testCols : undefined)
      .then((p) => {
        setPreview(p);
        if (!useCols) setDraft((d) => ({ ...d, trainCols: p.train?.colonne ?? {}, testCols: p.test?.colonne ?? {}, colsTouched: false }));
      })
      .catch((e) => setErr(msg(e))).finally(() => setPreviewBusy(false));
  };
  useEffect(() => {                                            // anteprima appena ci sono i tre file
    if (draftFiles(draft)) readPreview(false); else setPreview(null);
  }, [draft.train, draft.test, draft.taxonomy]);              // eslint-disable-line react-hooks/exhaustive-deps

  const wrap = (p: Promise<unknown>) => { setBusy(true); setErr(null); p.catch((e) => setErr(msg(e))).finally(() => setBusy(false)); };
  const act = (id: ActionId) => {
    switch (id) {
      case "cancel-draft": onExit(); break;
      case "start": {
        const f = draftFiles(draft);
        if (f) wrap(startRdiRun(f, buildOverrides(draft), draft.label || undefined).then((r) => onOpenRun(r.id)));
        break;
      }
      case "forward": setStep(Math.min(reachable(run), 1) as Step); break;
      case "stop": if (run) wrap(cancelRdiRun(run.id).then(setRun)); break;
      case "to-review": setStep(2); break;
      case "retry": if (run) wrap(retryRdiRun(run.id).then((r) => onOpenRun(r.id))); break;
      case "back": setStep((s) => Math.max(0, s - 1) as Step); break;
      case "to-delivery": setStep(3); break;
      case "download-all": if (run) wrap(downloadRdi(run.id, undefined, version).then(({ blob, name }) => saveBlob(blob, name))); break;
    }
  };

  let body: React.ReactNode;
  if (runId !== null && !run) body = loadErr ? <ErrorBlock message={loadErr} /> : <TableSkeleton rows={6} label="Caricamento del giro" />;
  else if (step === 0) body = run ? <DataSummary run={run} /> : (
    <DataStepView draft={draft} onChange={(p) => setDraft((d) => ({ ...d, ...p }))} preview={preview} previewBusy={previewBusy}
      settings={settings} busy={busy} onReread={() => readPreview(true)}
      onKit={(v) => wrap(getRdiKit(v).then((k) => setDraft((d) => kitDraft(d, k))))}
      onRehearsal={() => wrap(startRdiRehearsal(true).then(onExit))} />);
  else if (step === 1) body = <ProcessingView run={run!} now={now} />;
  else if (step === 2) body = <ReviewStep key={target ? `${target.task}:${target.post}` : "review"} runId={run!.id}
    initialTask={target?.task} initialPost={target?.post} />;
  else body = <DeliveryStep runId={run!.id} version={version} onVersion={setVersion}
    onBackToReview={(task, post) => { setTarget({ task, post }); setStep(2); }} />;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <RunHeader run={run} draftLabel={draft.label} step={step} onStep={setStep} onBack={onExit} now={now} />
      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">
        {err && <InlineMessage tone="error" className="mb-4">{err}</InlineMessage>}
        {body}
      </div>
      <BottomBar bar={bottomBar(step, run, { canStart: canStart(draft, preview), busy })} onAction={act} />
    </div>
  );
}
```

- [ ] **Step 6: `RdiSection.tsx`** — sostituire tutto il file con:

```tsx
import { useState } from "react";
import { takeNavIntent } from "@/lib/navIntent";
import { RunListPage } from "./run/RunList";
import { RunWorkspace } from "./run/RunWorkspace";

/** Classificazione testi: elenco dei giri oppure area di lavoro di un giro (nuovo o esistente), a tutta altezza. */
export function RdiSection({ onNavigate }: { onNavigate?: (section: "ai", tab?: string) => void }) {
  const [open, setOpen] = useState<number | "new" | null>(() => (takeNavIntent("rt-rdi") === "new" ? "new" : null));
  if (open === null) {
    return (
      <div className="min-h-0 flex-1 overflow-y-auto p-6">
        <RunListPage onOpen={setOpen} onNew={() => setOpen("new")} onSettings={onNavigate ? () => onNavigate("ai") : undefined} />
      </div>
    );
  }
  return <RunWorkspace key={String(open)} runId={open === "new" ? null : open} onExit={() => setOpen(null)} onOpenRun={setOpen} />;
}
```

  (Rimuove anche l'avvolgimento temporaneo del Task 18 e la scheda «Configurazione»: `RdiActiveConfig.tsx` resta perché lo usa `ai.test.tsx`.)

- [ ] **Step 7: Scaletta** — in `RdiRehearsal.tsx` sostituire le voci di `SCALETTA` (gli id restano, `metodologia.pdf` deve comparire):

```ts
export const SCALETTA: { id: string; quando: string; cosa: string }[] = [
  { id: "semafori", quando: "Prima", cosa: "Semafori verdi: worker ML acceso, modello linguistico con chiave, embedding già nel worker" },
  { id: "connessione", quando: "Prima", cosa: "«Prova connessione» riuscita in Impostazioni › Modelli AI" },
  { id: "generale", quando: "Prima", cosa: "Prova generale superata: kit A, B, C e Foundry spento" },
  { id: "file", quando: "Minuti 0-5", cosa: "Scaricare training, test e tassonomia dal Portale Gare; Classificazione testi → Nuovo giro: colonne e tassonomia riconosciute nel passo Dati" },
  { id: "avvio", quando: "Minuti 5-20", cosa: "«Avvia elaborazione» con LLM; in parallelo un secondo giro solo locale come riserva" },
  { id: "controlli", quando: "Minuti 20-35", cosa: "Revisione dei casi incerti (facoltativa), prima i disaccordi: i casi non rivisti restano come deciso dal modello" },
  { id: "consegna", quando: "Minuti 35-45", cosa: "Consegna: controlli §7 verdi sulla versione scelta; firma digitale di metodologia.pdf; caricamento dei tre CSV e del PDF firmato; «Trasmetti Risposta»" },
  { id: "margine", quando: "Minuti 45-60", cosa: "Margine. Se il giro non chiude: «Solo modello» del giro di riserva, oppure piano B dal worker (rerun --local-only, vedi runbook)" },
  { id: "pulizia", quando: "Dopo", cosa: "Eliminare i giri con il materiale della Banca: non va conservato né condiviso" },
];
```

- [ ] **Step 8: Eliminare la vista vecchia**

```bash
git rm frontend/src/components/reptech/rdi/RdiWizard.tsx frontend/src/components/reptech/rdi/RdiRunView.tsx
grep -rn "RdiWizard\|RdiRunView\|RdiRuns\b" frontend/src || echo "nessun riferimento rimasto"
```

Expected: «nessun riferimento rimasto».

- [ ] **Step 9: Eseguire, deve passare; poi tutta la suite frontend e la build**

Run: `cd frontend && npx vitest run && npx tsc --noEmit -p . && npm run build`
Expected: PASS, build riuscita.

- [ ] **Step 10: Commit**

```bash
git add frontend/src/components/reptech/rdi
git commit -m "feat(rdi-ui): elenco dei giri e area di lavoro in 4 passi; via wizard e vista vecchia"
```

---

## Task 27: Documentazione d'uso e verifica finale [17]

**Files:**
- Modify: `docs/reptech/prova-rdi.md` (etichette e percorso)
- Script di prova temporaneo `/tmp/rdi_e2e.py` (fuori dal repo, non va committato)

- [ ] **Step 1: Documentazione** — in `docs/reptech/prova-rdi.md`:
  - «Valutazione su dataset» → «Classificazione testi» ovunque;
  - le istruzioni del giorno della prova seguono i 4 passi (Dati → Elaborazione → Revisione → Consegna), con «Kit di prova» nel passo Dati e la scelta «Con correzioni / Solo modello» nella Consegna;
  - una riga sui parametri «Revisione» in Impostazioni › Modelli AI › Motori (margine 15, banda 15, similarità 30, motivazioni 60 s);
  - la scheda «Configurazione» non esiste più: la configurazione del giro è nel passo Dati.

- [ ] **Step 2: Suite complete**

Run:
```bash
cd backend && ../.venv/bin/python -m pytest -q -p no:warnings
cd ../frontend && npx vitest run && npx tsc --noEmit -p . && npm run build
cd ../backend && ../.venv/bin/python -c "from alembic.config import Config; from alembic.script import ScriptDirectory; print(ScriptDirectory.from_config(Config('alembic.ini')).get_heads())"
```
Expected: tutti i test verdi; build riuscita; `['d0e1f2a3b4c5']`.

- [ ] **Step 3: Prova locale sul set realistico** — scrivere `/tmp/rdi_e2e.py` (non nel repo):

```python
"""Giro completo sul set di sviluppo realistico: runner con revisione, poi consegna corretta e solo modello."""
import json, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from app.reptech.core.rdi import runner as R
from app.reptech.core.rdi import writer as W
from app.reptech.core.rdi.score import score_outputs
from app.reptech.core.rdi.taxonomy import load_taxonomy
from app.reptech.core.rdi.validate import check_all

kit = Path.home() / "reptech-rdi-dev" / "dev1"
inputs = R.Inputs((kit / "training_set.csv").read_bytes(), "training_set.csv", (kit / "dataset_test.csv").read_bytes(),
                  "dataset_test.csv", (kit / "tassonomia.json").read_bytes(), "tassonomia.json")
cfg = R.RunConfig(embedding_model=None, sentiment_engine="local", topic_engine="local", llm_topic_names=False)
out = Path(tempfile.mkdtemp(prefix="rdi_e2e_"))
t0 = time.time()
live: dict = {}
rep = R.run(inputs, out, cfg, live=live)
print("secondi", round(time.time() - t0), "ok", rep.ok)
for t, v in rep.review["tasks"].items():
    print(t, "trovati", v["found"], "tenuti", len(v["cases"]), "criterio:", v["criterion"], v.get("error", ""))
assert json.dumps(rep.review) and json.dumps(rep.predictions)
assert set(live["incerti"]) == {"sentiment", "topic", "topic_modeling"}
assert len(rep.predictions["ids"]) == len(rep.predictions["sentiment"])
tax = load_taxonomy(inputs.taxonomy)
assert all(c.ok for c in check_all(out, rep.predictions["ids"], tax))
golden = (kit / "golden_test.csv").read_bytes()
print("golden solo modello", score_outputs(out, golden, "golden_test.csv", tax)["sentiment_punti"])
# correzione «oracolo» dei primi 20 casi di sentiment con il golden: il punteggio non deve scendere
gold = {l.split(";")[0].strip('"'): l.split(";")[1].strip('"') for l in golden.decode("utf-8").splitlines()[1:]}
sent = list(rep.predictions["sentiment"])
pos = {pid: i for i, pid in enumerate(rep.predictions["ids"])}
for c in rep.review["tasks"]["sentiment"]["cases"][:20]:
    if c["post_id"] in gold:
        sent[pos[c["post_id"]]] = gold[c["post_id"]]
W.write_all(out, classification=W.classification_rows(rep.predictions["ids"], sent, rep.predictions["topic"]))
assert all(c.ok for c in check_all(out, rep.predictions["ids"], tax))
print("golden con 20 correzioni", score_outputs(out, golden, "golden_test.csv", tax)["sentiment_punti"])
```

Run: `cd backend && ../.venv/bin/python /tmp/rdi_e2e.py`
Expected: per ogni task un numero di casi > 0 e ≤ 200, controlli §7 verdi prima e dopo le correzioni, punteggio con correzioni ≥ solo modello, tempo totale entro i minuti di un giro normale sul set (la revisione aggiunge pochi secondi).

- [ ] **Step 4 (facoltativo, consigliato prima del 16/12): percorso dall'interfaccia** — avviare backend con `RDI_INLINE=1` e frontend in sviluppo (come da `docs/reptech/prova-rdi.md`), poi: Classificazione testi → Nuovo giro → «Kit A (CSV ;)» → Avvia elaborazione → Vai alla revisione → 3 decisioni da tastiera (`1`, `Invio`, `S`) e una sui topic (`↓`, `spazio`, `Invio`) → Vai alla consegna → controlli §7 verdi in entrambe le versioni → «Scarica tutto (.zip)» con e senza correzioni; aprire `metodologia.pdf` e verificare la sezione «Revisione umana» prima di «Controlli preliminari (§7)».

- [ ] **Step 5: Commit**

```bash
git add docs/reptech/prova-rdi.md
git commit -m "docs(rdi): Classificazione testi in 4 passi nella guida della prova"
```
