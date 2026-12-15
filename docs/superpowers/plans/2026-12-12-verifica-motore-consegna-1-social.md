# Verifica del motore — consegna 1 (social) — piano di lavoro

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** dimostrare con prove, requisito per requisito, che la catena social del motore (contenuti di interesse, interlocuzioni, risposte, reiterazioni, esiti, indicatori) calcola ciò che chiedono RF-SOCIAL-OBB-002…015 e RF-WEB-DASH-SOC-OBB-009, e correggere dove non lo fa.

**Architecture:** una cartella di prove di conformità (`backend/tests/conformita/`) con scenari marcati per codice di requisito, un secondo calcolo indipendente degli indicatori confrontato con il motore sui dati dimostrativi, e un comando che produce la tabella requisito → prove → esito. L'unica modifica al motore già decisa è la doppia reiterazione (senza e con argomento).

**Tech Stack:** Python 3.12, pytest, SQLAlchemy 2, Alembic; React 18 + TypeScript per il ritocco in dashboard.

**Spec:** `docs/superpowers/specs/2026-12-12-verifica-motore-design.md`

---

## Regole che valgono per tutto il piano

- Cartella di lavoro: `/Users/emilianonarducci/.config/superpowers/worktrees/reptech/rdi-prova`, ramo `feat/verifica-motore`.
- Comando delle prove backend: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings <percorso>`.
- Il testo letterale del capitolato **non entra nel repository**: né nei commenti, né nei nomi, né nei messaggi di commit. Sta in `/private/tmp/claude-501/s/293142558060/scratchpad/pdf/cap.txt` (requisiti social: righe 474–700; SOC-009: righe 1669–1683). Nessun invio a servizi esterni.
- **Errore chiaro** (testo univoco, codice diverso): si scrive lo scenario che fallisce, si corregge, si annota nel resoconto.
- **Ambiguità** (testo ambiguo o silente): ci si ferma e si pone la domanda all'utente, una per volta, con letture possibili, pro, contro e grado di aderenza. Nessuna scelta autonoma.
- Una modifica alla struttura dei dati oltre la colonna `reiteration_same_topic` richiede conferma preventiva.
- Niente push, niente unione su `main`, niente rilascio.
- Ogni commit termina con `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.
- File fuori dal repository (riservati): `/private/tmp/claude-501/s/293142558060/scratchpad/verifica/lettura-social.md`, `/private/tmp/claude-501/s/293142558060/scratchpad/verifica/interpretazioni.md`, `/private/tmp/claude-501/s/293142558060/scratchpad/verifica/resoconto-consegna-1.md`.

## File

| File | Azione | Responsabilità |
|---|---|---|
| `backend/pytest.ini` | modifica | registra il marcatore `requisito` |
| `backend/tests/conformita/__init__.py` | nuovo | pacchetto |
| `backend/tests/conformita/scenari.py` | nuovo | costruttori di casi |
| `backend/tests/conformita/tracciabilita.py` | nuovo | tabella requisito → prove → esito |
| `backend/tests/conformita/test_tracciabilita.py` | nuovo | prova della tabella |
| `backend/tests/conformita/test_rf_social_0NN.py` | nuovi | scenari, un requisito per file |
| `backend/tests/conformita/test_rf_dash_soc_009.py` | nuovo | quote ed esiti |
| `backend/tests/conformita/ricalcolo.py` | nuovo | secondo calcolo indipendente |
| `backend/tests/conformita/test_ricalcolo_demo.py` | nuovo | confronto sui dati dimostrativi |
| `backend/app/reptech/interlocutions.py` | modifica | doppia reiterazione |
| `backend/app/models/reptech.py` | modifica | colonna `reiteration_same_topic` |
| `backend/alembic/versions/f2a3b4c5d6e7_reiteration_same_topic.py` | nuovo | migrazione |
| `backend/app/reptech/analytics.py`, `indicators.py`, `reports.py`, `backend/app/api/reptech.py` | modifica | nuovo indicatore |
| `backend/app/reptech/core/outcome.py`, `backend/app/help/defaults.py`, `backend/app/service/manuals/user.md`, `docs/reptech/servizio.md` | modifica | testi |
| `frontend/src/api.ts`, `components/reptech/ReptechSocial.tsx`, `components/reptech/MentionReader.tsx` | modifica | «di cui sullo stesso argomento» |
| `backend/tests/test_reptech_interlocutions.py`, `test_rdi_review_store.py` | modifica | prove esistenti da allineare |

---

### Task 1: Lettura a fronte

**Files:**
- Create (fuori repo): `/private/tmp/claude-501/s/293142558060/scratchpad/verifica/lettura-social.md`

- [ ] **Step 1: Leggere per intero i moduli della consegna**

`backend/app/reptech/enrich.py`, `exclusions.py`, `interlocutions.py`, `core/outcome.py`, `core/sources.py`, `classifier.py` (solo come si salvano giudizio, score e interlocuzione), `analytics.py` righe 1–360 e 493–528, `indicators.py`, e il testo dei requisiti nelle righe indicate sopra.

- [ ] **Step 2: Compilare la tabella di lettura**

Per ciascun requisito RF-SOCIAL-OBB-002…015 e RF-WEB-DASH-SOC-OBB-009 una riga con: cosa chiede il testo (parole proprie), dove sta nel codice (`file:riga`), cosa fa il codice, esito (`conforme` | `errore chiaro` | `ambiguità`), nota.

- [ ] **Step 3: Verificare uno per uno i punti già emersi**

Questi punti sono stati notati durante la progettazione. Ognuno va confermato o scartato sul codice e classificato:

1. **Argomento assente.** `find_reiterations` confronta `prev.get("topic") == cur.get("topic")`: due interlocuzioni senza argomento risultano «stesso argomento».
2. **Stesso utente su canali diversi.** Reiterazioni e autori usano il solo nome utente normalizzato, senza canale: lo stesso nome su due fonti è la stessa persona.
3. **Insieme dei candidati.** `run_interlocutions` non esclude spam e duplicati (`Mention.spam`, `Mention.is_duplicate`), `fetch_rows` sì: un post escluso dagli indicatori può fare da «precedente» in una catena o ricevere una risposta.
4. **Tempo medio di prima risposta.** In `analytics.social` è calcolato sulle sole interlocuzioni esplicite con risposta; il requisito degli indicatori parla di interlocuzioni senza distinguere, quello di dashboard di esplicite.
5. **Numero e percentuale di prime risposte.** Stessa questione: `explicit_answered` e `answered` esistono entrambi, la percentuale solo per le esplicite.
6. **Esito favorevole.** Contato solo tra le interlocuzioni con risposta abbinata; un ringraziamento pubblico senza risposta abbinata non produce esito.
7. **Tempo di risoluzione.** Misurato dall'apertura al contenuto che dà l'esito positivo, non alla risposta dell'ente.
8. **Finestre non scritte nel testo.** 7 giorni per l'abbinamento euristico della risposta, 14 giorni per l'esito.
9. **Una risposta per interlocuzione.** L'abbinamento è uno a uno: una risposta dell'ente a un thread con due interlocuzioni dello stesso utente ne chiude una sola.
10. **Trasferimento in privato.** Riconosciuto da espressioni fisse nella risposta dell'ente (`_PRIVATE_RE`); verificare falsi positivi evidenti (per esempio «dm» dentro un'altra parola è escluso dal confine di parola, «direct» in un testo inglese no).
11. **Repost e like.** `likes`/`shares` assenti contano zero nelle medie.
12. **Post dell'ente verso utenti specifici.** Contati se hanno un post padre, una citazione o sono risposta a un utente privato.
13. **Score.** Massimo due cifre decimali per post: verificare dove avviene l'arrotondamento al salvataggio.
14. **Interlocuzioni per 100.000 rapporti e ottili.** Calcolati in `annual.py`; verificare che siano raggiungibili anche come indicatore social o solo nella vista annuale.

- [ ] **Step 4: Chiudere il file con due elenchi**

`## Errori chiari` (numerati E1, E2…) e `## Ambiguità` (numerate Q1, Q2…), ciascuno con riferimento `file:riga`.

Nessun commit: il file resta fuori dal repository.

### Task 2: Domande sulle ambiguità

**Files:**
- Create (fuori repo): `/private/tmp/claude-501/s/293142558060/scratchpad/verifica/interpretazioni.md`

- [ ] **Step 1: Porre le domande**

Per ogni voce Q dell'elenco, un messaggio all'utente con: cosa dice il testo, cosa fa oggi l'app, le letture possibili (2 o 3), per ciascuna pro, contro e grado di aderenza (piena / parziale / da confermare con la Banca), e una raccomandazione. Una domanda per messaggio. Non si procede al Task 3 finché l'elenco non è chiuso.

- [ ] **Step 2: Registrare le decisioni**

In `interpretazioni.md`, per ogni voce: codice del requisito, lettura scelta, data, conseguenza sul codice (`nessuna` oppure cosa cambia). Prima voce, già decisa il 2026-12-12:

```markdown
## I1 — RF-SOCIAL-OBB-006, reiterazione e argomento
- Scelta: «Reiterazioni» = stesso utente, stesso ente, entro 7 giorni dall'invio precedente, senza
  guardare l'argomento. Accanto «di cui sullo stesso argomento». Due colonne nel file.
- Esito negativo: solo con reiterazione sullo stesso argomento.
- Conseguenza: Task 5–8 del piano.
```

- [ ] **Step 3: Aggiornare il piano se le decisioni lo richiedono**

Ogni decisione che cambia il codice diventa un task aggiunto in coda a questo piano, nello stesso formato (prova che fallisce, correzione, prova che passa, commit).

### Task 3: Impalcatura delle prove di conformità

**Files:**
- Modify: `backend/pytest.ini`
- Create: `backend/tests/conformita/__init__.py`, `backend/tests/conformita/scenari.py`

- [ ] **Step 1: Registrare il marcatore**

`backend/pytest.ini` diventa:

```ini
[pytest]
testpaths = tests
python_files = test_*.py
addopts = -q
markers =
    requisito(codice): prova di conformità del requisito indicato
```

- [ ] **Step 2: Creare il pacchetto e i costruttori**

`backend/tests/conformita/__init__.py`: file vuoto.

`backend/tests/conformita/scenari.py`:

```python
"""Costruttori di casi per le prove di conformità.

Due livelli:
- regole pure di `interlocutions` (dizionari): `il`, `ep`, `up`;
- indicatori di `analytics.social` a valle di etichette date (oggetti semplici): `riga`, `interloc`.
"""
from datetime import datetime, timedelta
from types import SimpleNamespace

T0 = datetime(2026, 5, 4, 9, 0)
G = timedelta(days=1)
MIN = timedelta(minutes=1)


def il(i, autore="anna", ente="xyz", ext=None, thread=None, canale="Twitter", quando=T0, argomento="conti"):
    """Interlocuzione candidata."""
    return {"id": i, "external_id": ext, "thread_id": thread, "entity_key": ente, "author": autore,
            "channel": canale, "published_at": quando, "topic": argomento}


def ep(i, ente="xyz", padre=None, thread=None, canale="Twitter", quando=T0 + timedelta(hours=2),
       cita=("anna",), testo="@anna verifichiamo", ext=None):
    """Post dell'account dell'ente."""
    return {"id": i, "entity_key": ente, "parent_external_id": padre, "thread_id": thread, "channel": canale,
            "published_at": quando, "mentions": set(cita), "text": testo, "external_id": ext}


def up(i, autore="anna", quando=T0 + timedelta(hours=5), testo="grazie, risolto", giudizio=None, padre=None,
       thread=None, ente="xyz", canale="Twitter", ext=None):
    """Contenuto successivo dell'utente."""
    return {"id": i, "author": autore, "published_at": quando, "text": testo, "sentiment_class": giudizio,
            "parent_external_id": padre, "thread_id": thread, "target_entity": ente, "channel": canale,
            "external_id": ext}


def riga(i, ruolo="utente", tipo="post", ente="xyz", menzione="explicit", privato=False, interlocuzione=False,
         giudizio="neutro", score=0.0, argomento=None, like=0, repost=0, quando=T0, autore="anna",
         canale="Twitter", padre=None, e_repost=None, cita_utente=None):
    """Riga come la restituisce `analytics.fetch_rows`."""
    return SimpleNamespace(
        id=i, published_at=quando, channel=canale, language="it", likes=like, shares=repost,
        parent_external_id=padre, author_handle=autore, source_type=tipo, author_role=ruolo,
        author_entity=ente if ruolo == "ente" else None, is_private_user=privato, target_entity=ente,
        mention_kind=menzione if ruolo == "utente" else None, sentiment_class=giudizio, sentiment_score=score,
        is_interlocution=interlocuzione, topic_primary=argomento, topic_evidence=None, topic_general=None,
        tone=None, sentiment_refined_from=None, is_repost=e_repost, mentions_user=cita_utente)


def interloc(mention_id, risposta=None, minuti=None, reiterazione_di=None, stesso_argomento=False, esito=None,
             minuti_risoluzione=None, privato=False, metodo="none"):
    """Riga della tabella `interlocution`."""
    return SimpleNamespace(
        mention_id=mention_id, response_mention_id=risposta, response_minutes=minuti,
        reiteration_of=reiterazione_di, reiteration_same_topic=stesso_argomento, outcome=esito,
        resolution_minutes=minuti_risoluzione, private_handoff=privato,
        match_method=metodo if risposta is None else ("metadata" if metodo == "none" else metodo))
```

- [ ] **Step 3: Verificare che la raccolta non segnali errori**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita --collect-only`
Expected: `no tests collected` senza errori di importazione né avvisi di marcatore sconosciuto.

- [ ] **Step 4: Commit**

```bash
git add backend/pytest.ini backend/tests/conformita/__init__.py backend/tests/conformita/scenari.py
git commit -m "test: impalcatura delle prove di conformità ai requisiti

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

### Task 4: Tabella di tracciabilità

**Files:**
- Create: `backend/tests/conformita/tracciabilita.py`, `backend/tests/conformita/test_tracciabilita.py`

- [ ] **Step 1: Scrivere la prova che fallisce**

`backend/tests/conformita/test_tracciabilita.py`:

```python
from tests.conformita.tracciabilita import tabella


def test_tabella_conta_esiti_e_segnala_i_requisiti_senza_prove():
    esiti = {"RF-A-001": {"superate": 2, "fallite": 0, "saltate": 0},
             "RF-A-002": {"superate": 1, "fallite": 1, "saltate": 0}}
    righe = tabella(esiti, attesi=["RF-A-001", "RF-A-002", "RF-A-003"])
    assert righe == [("RF-A-001", 2, 2, 0, 0, "ok"),
                     ("RF-A-002", 2, 1, 1, 0, "FALLITO"),
                     ("RF-A-003", 0, 0, 0, 0, "SENZA PROVE")]


def test_tabella_riporta_anche_i_requisiti_non_attesi():
    righe = tabella({"RF-Z-009": {"superate": 1, "fallite": 0, "saltate": 0}}, attesi=[])
    assert righe == [("RF-Z-009", 1, 1, 0, 0, "ok")]
```

- [ ] **Step 2: Eseguirla e vederla fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita/test_tracciabilita.py`
Expected: FAIL, `ModuleNotFoundError: No module named 'tests.conformita.tracciabilita'`

- [ ] **Step 3: Scrivere il comando**

`backend/tests/conformita/tracciabilita.py`:

```python
"""Tabella requisito → prove → esito. Uso, da `backend/`: python -m tests.conformita.tracciabilita

Esegue le prove di `tests/conformita`, raggruppa gli esiti per marcatore `requisito` e segnala i
requisiti attesi che non hanno prove. Esce con 1 se una prova fallisce o un requisito è scoperto.
"""
from __future__ import annotations

import sys
from collections import defaultdict

import pytest

ATTESI_SOCIAL = [f"RF-SOCIAL-OBB-{n:03d}" for n in range(2, 16)] + ["RF-WEB-DASH-SOC-OBB-009"]
ATTESI = ATTESI_SOCIAL


def _vuoto() -> dict:
    return {"superate": 0, "fallite": 0, "saltate": 0}


class Raccolta:
    def __init__(self) -> None:
        self.esiti: dict[str, dict] = defaultdict(_vuoto)
        self._requisiti: dict[str, list[str]] = {}

    def pytest_collection_modifyitems(self, items) -> None:
        for it in items:
            self._requisiti[it.nodeid] = [m.args[0] for m in it.iter_markers("requisito") if m.args]

    def pytest_runtest_logreport(self, report) -> None:
        if report.when == "call":
            chiave = "superate" if report.passed else "fallite"
        elif report.when == "setup" and report.skipped:
            chiave = "saltate"
        elif report.when == "setup" and report.failed:
            chiave = "fallite"
        else:
            return
        for r in self._requisiti.get(report.nodeid, []):
            self.esiti[r][chiave] += 1


def tabella(esiti: dict[str, dict], attesi: list[str] = ATTESI) -> list[tuple]:
    out = []
    for r in list(attesi) + sorted(k for k in esiti if k not in attesi):
        e = esiti.get(r) or _vuoto()
        n = e["superate"] + e["fallite"] + e["saltate"]
        stato = "SENZA PROVE" if n == 0 else "FALLITO" if e["fallite"] else "ok"
        out.append((r, n, e["superate"], e["fallite"], e["saltate"], stato))
    return out


def main() -> int:
    racc = Raccolta()
    pytest.main(["tests/conformita", "-q", "-p", "no:warnings", "--no-header"], plugins=[racc])
    righe = tabella(racc.esiti)
    print(f"\n{'requisito':<28}{'prove':>6}{'ok':>5}{'fallite':>9}{'saltate':>9}  stato")
    for r, n, ok, ko, sk, stato in righe:
        print(f"{r:<28}{n:>6}{ok:>5}{ko:>9}{sk:>9}  {stato}")
    return 1 if any(x[5] != "ok" for x in righe) else 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Eseguire la prova e vederla passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita/test_tracciabilita.py`
Expected: `2 passed`

- [ ] **Step 5: Commit**

```bash
git add backend/tests/conformita/tracciabilita.py backend/tests/conformita/test_tracciabilita.py
git commit -m "test: tabella di tracciabilità requisito → prove → esito

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

### Task 5: Doppia reiterazione nelle regole

**Files:**
- Modify: `backend/app/reptech/interlocutions.py` (docstring, `find_reiterations`, `run_interlocutions`)
- Modify: `backend/tests/test_reptech_interlocutions.py:54-60`
- Create: `backend/tests/conformita/test_rf_social_006.py`

- [ ] **Step 1: Scrivere gli scenari che falliscono**

`backend/tests/conformita/test_rf_social_006.py`:

```python
"""Reiterazioni: stesso utente, stesso ente, entro 7 giorni da ciascun invio. L'argomento non entra
nella regola; a parte si conta quante reiterazioni sono sullo stesso argomento."""
import pytest

from app.reptech.interlocutions import find_reiterations
from tests.conformita.scenari import G, MIN, T0, il

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-006")


def test_argomento_diverso_e_comunque_reiterazione():
    casi = [il(1), il(2, quando=T0 + G, argomento="truffe")]
    assert find_reiterations(casi) == {2: 1}
    assert find_reiterations(casi, same_topic=True) == {}


def test_sette_giorni_esatti_dentro_un_minuto_dopo_fuori():
    assert find_reiterations([il(1), il(2, quando=T0 + 7 * G)]) == {2: 1}
    assert find_reiterations([il(1), il(2, quando=T0 + 7 * G + MIN)]) == {}


def test_la_finestra_riparte_da_ciascun_invio():
    casi = [il(1), il(2, quando=T0 + 6 * G), il(3, quando=T0 + 12 * G), il(4, quando=T0 + 30 * G)]
    assert find_reiterations(casi) == {2: 1, 3: 2}          # 3 è a 12 giorni da 1 ma a 6 da 2


def test_altro_utente_o_altro_ente_non_contano():
    casi = [il(1), il(2, quando=T0 + G, ente="abc"), il(3, quando=T0 + G, autore="bruno")]
    assert find_reiterations(casi) == {}


def test_ogni_reiterazione_punta_alla_piu_recente_precedente():
    casi = [il(1), il(2, quando=T0 + G, argomento="truffe"), il(3, quando=T0 + 2 * G)]
    assert find_reiterations(casi) == {2: 1, 3: 2}
    assert find_reiterations(casi, same_topic=True) == {3: 1}   # stesso argomento di 1, non di 2


def test_stesso_argomento_e_sempre_un_sottoinsieme():
    casi = [il(1), il(2, quando=T0 + G, argomento="truffe"), il(3, quando=T0 + 2 * G),
            il(4, quando=T0 + 3 * G, argomento="app")]
    assert set(find_reiterations(casi, same_topic=True)) <= set(find_reiterations(casi))


def test_stesso_istante_o_senza_data_o_senza_autore_non_contano():
    assert find_reiterations([il(1), il(2)]) == {}
    assert find_reiterations([il(1), il(2, quando=None)]) == {}
    assert find_reiterations([il(1, autore=""), il(2, autore="", quando=T0 + G)]) == {}
```

- [ ] **Step 2: Eseguirli e vederli fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita/test_rf_social_006.py`
Expected: FAIL, `TypeError: find_reiterations() got an unexpected keyword argument 'same_topic'`

- [ ] **Step 3: Modificare `find_reiterations`**

In `backend/app/reptech/interlocutions.py` sostituire la funzione `find_reiterations` con:

```python
def find_reiterations(interlocutions: list[dict], same_topic: bool = False) -> dict[int, int]:
    """{id: id dell'interlocuzione precedente}. Senza `same_topic` la precedente è la più recente
    dello stesso utente verso lo stesso ente entro 7 giorni (RF-SOCIAL-OBB-006); con `same_topic`
    è la più recente che ha anche lo stesso argomento principale."""
    groups: dict[tuple, list[dict]] = {}
    for il in interlocutions:
        if il["published_at"] is not None and il["author"]:
            groups.setdefault((il["author"], il["entity_key"]), []).append(il)
    out: dict[int, int] = {}
    for items in groups.values():
        items.sort(key=lambda x: (x["published_at"], x["id"]))
        for i, cur in enumerate(items):
            for prev in reversed(items[:i]):
                gap = cur["published_at"] - prev["published_at"]
                if gap > REITERATION_WINDOW:
                    break
                if gap > timedelta(0) and (not same_topic or prev.get("topic") == cur.get("topic")):
                    out[cur["id"]] = prev["id"]
                    break
    return out
```

Se la decisione Q sul punto 1 del Task 1 («argomento assente») stabilisce che due interlocuzioni senza argomento non sono «stesso argomento», la condizione diventa `(not same_topic or (cur.get("topic") is not None and prev.get("topic") == cur.get("topic")))` e si aggiunge lo scenario corrispondente a `test_rf_social_006.py`.

Nel docstring del modulo sostituire il paragrafo «Reiterazione: …» con:

```python
Reiterazione (RF-SOCIAL-OBB-006): stesso utente → stesso ente entro 7 giorni dall'interlocuzione
precedente; ognuna punta alla precedente (catena). L'argomento non entra nella regola; a parte si
registra se esiste, nella stessa finestra, una precedente con lo stesso argomento principale
(`reiteration_same_topic`).
```

- [ ] **Step 4: Allineare la prova esistente**

In `backend/tests/test_reptech_interlocutions.py` sostituire `test_reiterations_chain_and_rules` con:

```python
def test_reiterations_chain_and_rules():
    ils = [il(1, at=T0), il(2, at=T0 + timedelta(days=6)), il(3, at=T0 + timedelta(days=12)),
           il(4, at=T0 + timedelta(days=30)),
           il(5, at=T0 + timedelta(days=1), topic="truffe"),            # altro argomento
           il(6, at=T0 + timedelta(days=2), entity="abc"),               # altro ente
           il(7, at=T0 + timedelta(days=2), author="bruno")]             # altro utente
    assert find_reiterations(ils, same_topic=True) == {2: 1, 3: 2}
    assert find_reiterations(ils) == {5: 1, 2: 5, 3: 2}                  # l'argomento non conta
```

- [ ] **Step 5: Eseguire e vedere passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita/test_rf_social_006.py tests/test_reptech_interlocutions.py`
Expected: tutte passate (la prova di catena completa `test_run_stages_end_to_end` passa ancora: usa `run_interlocutions`, non ancora toccata).

- [ ] **Step 6: Commit**

```bash
git add backend/app/reptech/interlocutions.py backend/tests/test_reptech_interlocutions.py backend/tests/conformita/test_rf_social_006.py
git commit -m "feat: reiterazione senza vincolo di argomento, con variante sullo stesso argomento

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

### Task 6: Colonna, migrazione, ricostruzione ed esito

**Files:**
- Modify: `backend/app/models/reptech.py:148`
- Create: `backend/alembic/versions/f2a3b4c5d6e7_reiteration_same_topic.py`
- Modify: `backend/app/reptech/interlocutions.py` (`run_interlocutions`), `backend/app/reptech/core/outcome.py:8`
- Modify: `backend/tests/test_rdi_review_store.py:36`
- Test: `backend/tests/conformita/test_rf_social_006.py` (aggiunta)

- [ ] **Step 1: Scrivere la prova di catena che fallisce**

Aggiungere in fondo a `backend/tests/conformita/test_rf_social_006.py`:

```python
def test_catena_completa_salva_entrambe_le_letture_e_lesito_segue_largomento(db, db_org_id):
    from datetime import datetime, timezone
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    q1 = add(db, pid, ds, "@bancaxyz conto bloccato, aiuto", author="anna", external_id="A1",
             at=datetime(2026, 5, 4, 9, tzinfo=U))
    add(db, pid, ds, "@anna verifichiamo subito", author="bancaxyz", parent_external_id="A1",
        at=datetime(2026, 5, 4, 10, tzinfo=U))
    q2 = add(db, pid, ds, "@bancaxyz ho ricevuto un sms falso, è una truffa?", author="anna",
             at=datetime(2026, 5, 6, 9, tzinfo=U))                      # altro argomento
    q3 = add(db, pid, ds, "@bancaxyz il conto bloccato è ancora lì", author="anna",
             at=datetime(2026, 5, 20, 9, tzinfo=U))                     # oltre 7 giorni da q2
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("neutro", (), True)))
    assert run_interlocutions(db, pid) == 3
    r = {x.mention_id: x for x in db.query(Interlocution)}
    assert r[q2].reiteration_of == r[q1].id and r[q2].reiteration_same_topic is False
    assert r[q1].reiteration_of is None and r[q3].reiteration_of is None
    # q2 riapre verso lo stesso ente ma su un altro argomento: non è un esito negativo di q1
    assert r[q1].outcome == "non_determinato"
```

Se nel caso l'argomento principale di q1 e q2 risultasse uguale (dipende dalle parole chiave di `TEMATICO` in `tests/reptech_helpers.py`: «conto bloccato» → `conti`, «sms falso»/«truffa» → `truffe`), stampare `MentionEnrichment.topic_primary` dei due post e correggere il testo del caso, non la regola.

- [ ] **Step 2: Eseguirla e vederla fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita/test_rf_social_006.py -k catena`
Expected: FAIL, `AttributeError: 'Interlocution' object has no attribute 'reiteration_same_topic'`

- [ ] **Step 3: Aggiungere la colonna al modello**

In `backend/app/models/reptech.py`, subito dopo la riga di `reiteration_of`:

```python
    # esiste, nella stessa finestra, una precedente con lo stesso argomento principale
    reiteration_same_topic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
```

e in cima al file aggiungere `false as sa_false` all'elenco tra parentesi di `from sqlalchemy import (JSON, Boolean, …)` (riga 8).

- [ ] **Step 4: Scrivere la migrazione**

`backend/alembic/versions/f2a3b4c5d6e7_reiteration_same_topic.py`:

```python
"""Reiterazioni: distinzione tra tutte e quelle sullo stesso argomento

Aggiunge interlocution.reiteration_same_topic. Le reiterazioni già registrate erano tutte sullo
stesso argomento (regola precedente): si marcano come tali. Quelle su argomento diverso compaiono
alla prima ricostruzione delle interlocuzioni del progetto.

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2a3b4c5d6e7"
down_revision: Union[str, Sequence[str], None] = "e1f2a3b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("interlocution", sa.Column("reiteration_same_topic", sa.Boolean(), nullable=False,
                                             server_default=sa.false()))
    op.execute(sa.text("UPDATE interlocution SET reiteration_same_topic = :t WHERE reiteration_of IS NOT NULL")
               .bindparams(t=True))


def downgrade() -> None:
    op.drop_column("interlocution", "reiteration_same_topic")
```

In `backend/tests/test_rdi_review_store.py` riga 36 sostituire `["e1f2a3b4c5d6"]` con `["f2a3b4c5d6e7"]` e il commento con `# reiterazioni sullo stesso argomento`.

- [ ] **Step 5: Usare le due letture nella ricostruzione**

In `run_interlocutions` (`backend/app/reptech/interlocutions.py`):

sostituire
```python
    reiter = find_reiterations(ils)
```
con
```python
    reiter = find_reiterations(ils)
    reiter_topic = find_reiterations(ils, same_topic=True)
```

sostituire
```python
    outcomes = detect_outcomes(ils, responses, eps, ups, reiter)
```
con
```python
    outcomes = detect_outcomes(ils, responses, eps, ups, reiter_topic)   # negativo solo sullo stesso argomento
```

e nella costruzione di `row`, dopo `match_method=resp[1] if resp else "none")`, aggiungere la riga:
```python
        row.reiteration_same_topic = il["id"] in reiter_topic
```

`detect_outcomes` non cambia: riceve già l'insieme di reiterazioni da trattare come segnale negativo.

In `backend/app/reptech/core/outcome.py` riga 8 sostituire
`oppure riapre l'interlocuzione sullo stesso tema (reiterazione);`
con
`oppure riapre l'interlocuzione sullo stesso argomento (una reiterazione su altro argomento non conta);`

- [ ] **Step 6: Eseguire e vedere passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita tests/test_reptech_interlocutions.py tests/test_rdi_review_store.py`
Expected: tutte passate.

- [ ] **Step 7: Provare la migrazione su PostgreSQL**

Se il PostgreSQL locale su `localhost:5545` è raggiungibile: creare un database temporaneo `reptech_vm`, eseguire `alembic upgrade head`, `alembic downgrade -1`, `alembic upgrade head` con `DATABASE_URL` puntata lì, poi eliminare il database. Expected: tre esecuzioni senza errori. Se non è raggiungibile, annotarlo nel resoconto come verifica non eseguita.

- [ ] **Step 8: Commit**

```bash
git add backend/app/models/reptech.py backend/alembic/versions/f2a3b4c5d6e7_reiteration_same_topic.py backend/app/reptech/interlocutions.py backend/app/reptech/core/outcome.py backend/tests/test_rdi_review_store.py backend/tests/conformita/test_rf_social_006.py
git commit -m "feat: colonna reiteration_same_topic; esito negativo solo sullo stesso argomento

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

### Task 7: Indicatore nel calcolo, nel file, nel report e nel lettore

**Files:**
- Modify: `backend/app/reptech/analytics.py:311,344`, `backend/app/reptech/indicators.py:44-45,137-138`, `backend/app/reptech/reports.py:166`, `backend/app/api/reptech.py:494`
- Create: `backend/tests/conformita/test_rf_social_015.py`

- [ ] **Step 1: Scrivere lo scenario che fallisce**

`backend/tests/conformita/test_rf_social_015.py`:

```python
"""Indicatori sulle interlocuzioni, a valle di etichette date. Risultati attesi calcolati a mano."""
import pytest

from app.reptech import analytics as ra
from app.reptech import indicators as ind
from tests.conformita.scenari import interloc, riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-015")


def _caso():
    righe = [
        riga(1, privato=True, interlocuzione=True, giudizio="negativo", score=-0.8, argomento="conti",
             like=4, repost=2, autore="anna"),
        riga(2, interlocuzione=True, giudizio="negativo", score=-0.4, argomento="conti", repost=1, autore="anna"),
        riga(3, menzione="implicit", privato=True, interlocuzione=True, giudizio="negativo", score=-0.6,
             argomento="truffe", like=2, autore="bruno"),
        riga(4, menzione="implicit", privato=True, giudizio="positivo", score=0.6, argomento="app",
             like=10, repost=3, autore="carla"),
        riga(5, ruolo="ente", padre="E1"),
        riga(6, ruolo="ente", e_repost=True),
    ]
    inter = {1: interloc(1, risposta=5, minuti=90.0, esito="positivo", minuti_risoluzione=300.0),
             2: interloc(2, reiterazione_di=101, stesso_argomento=True),
             3: interloc(3, risposta=7, minuti=30.0, reiterazione_di=102, esito="negativo")}
    return righe, inter


def test_conteggi_delle_interlocuzioni():
    i = ra.social(*_caso())["interlocutions"]
    assert (i["total"], i["explicit"], i["implicit"]) == (3, 2, 1)
    assert (i["reiterations"], i["reiterations_pct"], i["reiterations_same_topic"]) == (2, 66.7, 1)
    assert i["avg_score"] == -0.6
    assert [t["topic"] for t in i["topics"]] == ["conti", "truffe"]


def test_risposte_ed_esiti():
    i = ra.social(*_caso())["interlocutions"]
    assert (i["explicit_answered"], i["explicit_answered_pct"]) == (1, 50.0)
    assert i["avg_first_response_minutes"] == 90.0
    assert (i["answered"], i["resolved"], i["resolved_pct"]) == (2, 1, 50.0)
    assert i["avg_resolution_minutes"] == 300.0


def test_post_dello_stesso_utente():
    a = ra.social(*_caso())["posts"]["authors"]
    assert (a["users"], a["multi_post_users"], a["avg_posts_per_user"]) == (3, 1, 1.33)


def test_file_degli_indicatori_ha_le_due_colonne():
    righe, inter = _caso()
    nomi = [c for c, _ in ind.SOCIAL_COLUMNS]
    assert nomi.index("reiterazioni_stesso_argomento") == nomi.index("reiterazioni") + 1
    r = ind.social_row(righe, inter, "xyz", {}, {})
    assert (r["reiterazioni"], r["reiterazioni_stesso_argomento"], r["reiterazioni_pct"]) == (2, 1, 66.7)
    assert set(nomi) == set(r)                                  # ogni colonna dichiarata ha un valore
```

Le aspettative su tempo medio di prima risposta e sulle quote seguono il comportamento attuale; se una decisione del Task 2 (punti 4, 5, 6) lo cambia, questi valori si aggiornano nel task aggiunto per quella decisione.

- [ ] **Step 2: Eseguirlo e vederlo fallire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita/test_rf_social_015.py`
Expected: FAIL, `KeyError: 'reiterations_same_topic'` e `ValueError: 'reiterazioni_stesso_argomento' is not in list`

- [ ] **Step 3: Aggiungere l'indicatore al calcolo**

In `backend/app/reptech/analytics.py`, funzione `social`:

dopo `reiter = [il for il in il_rows if il.reiteration_of]` aggiungere
```python
    reiter_topic = [il for il in reiter if getattr(il, "reiteration_same_topic", False)]
```
e sostituire la riga
```python
            "reiterations": len(reiter), "reiterations_pct": _pct(len(reiter), len(ils)),
```
con
```python
            "reiterations": len(reiter), "reiterations_pct": _pct(len(reiter), len(ils)),
            "reiterations_same_topic": len(reiter_topic),
```

- [ ] **Step 4: Aggiungere la colonna al file**

In `backend/app/reptech/indicators.py`, in `SOCIAL_COLUMNS`, sostituire

```python
    ("reiterazioni", "Reiterazioni (stesso utente, ente e tema entro 7 giorni)"),
```
con
```python
    ("reiterazioni", "Reiterazioni (stesso utente verso lo stesso ente entro 7 giorni dall'invio precedente)"),
    ("reiterazioni_stesso_argomento", "di cui sullo stesso argomento"),
```

e in `social_row` sostituire
```python
        "interlocuzioni_implicite": i["implicit"], "reiterazioni": i["reiterations"],
```
con
```python
        "interlocuzioni_implicite": i["implicit"], "reiterazioni": i["reiterations"],
        "reiterazioni_stesso_argomento": i["reiterations_same_topic"],
```

- [ ] **Step 5: Report e lettore**

In `backend/app/reptech/reports.py` riga 166 sostituire
```python
            ("Interlocuzioni", i["total"]), ("Reiterazioni", i["reiterations"]),
```
con
```python
            ("Interlocuzioni", i["total"]), ("Reiterazioni", i["reiterations"]),
            ("di cui sullo stesso argomento", i["reiterations_same_topic"]),
```

In `backend/app/api/reptech.py` riga 494 sostituire
```python
                "reiteration": il.reiteration_of is not None},
```
con
```python
                "reiteration": il.reiteration_of is not None,
                "reiteration_same_topic": bool(il.reiteration_same_topic)},
```

- [ ] **Step 6: Eseguire e vedere passare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita tests/test_reptech_social_indicators.py tests/test_reptech_interlocutions.py -k "not demo"`
Expected: tutte passate. Poi cercare altre prove che contano le colonne del file o il contenuto del report:
`grep -rn "SOCIAL_COLUMNS\|Reiterazioni" backend/tests` — ogni prova che fallisce per la colonna in più si aggiorna al nuovo numero di colonne.

- [ ] **Step 7: Commit**

```bash
git add backend/app/reptech/analytics.py backend/app/reptech/indicators.py backend/app/reptech/reports.py backend/app/api/reptech.py backend/tests/conformita/test_rf_social_015.py
git commit -m "feat: reiterazioni sullo stesso argomento in indicatori, file, report e lettore

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

### Task 8: Dashboard e testi

**Files:**
- Modify: `frontend/src/api.ts:909,962`, `frontend/src/components/reptech/ReptechSocial.tsx:73-74`, `frontend/src/components/reptech/MentionReader.tsx:121`
- Modify: `backend/app/help/defaults.py:35`, `backend/app/service/manuals/user.md:47`, `docs/reptech/servizio.md`

- [ ] **Step 1: Tipi**

In `frontend/src/api.ts` riga 909 sostituire `reiterations: number; reiterations_pct: number | null;` con
`reiterations: number; reiterations_pct: number | null; reiterations_same_topic?: number;`

Alla riga 962 sostituire `reiteration: boolean;` con `reiteration: boolean; reiteration_same_topic?: boolean;`

- [ ] **Step 2: Indicatore in Social**

In `frontend/src/components/reptech/ReptechSocial.tsx` sostituire

```tsx
        <Kpi label="Reiterazioni" value={n(i.reiterations)} sub={`${formatPct(i.reiterations_pct)} delle interlocuzioni`}
          hint="Lo stesso utente riapre un'interlocuzione verso lo stesso ente, sullo stesso tema, entro 7 giorni." />
```
con
```tsx
        <Kpi label="Reiterazioni" value={n(i.reiterations)}
          sub={`${formatPct(i.reiterations_pct)} delle interlocuzioni · di cui ${n(i.reiterations_same_topic ?? 0)} sullo stesso argomento`}
          hint="Lo stesso utente si rivolge di nuovo allo stesso ente entro 7 giorni dall'invio precedente. «Sullo stesso argomento»: nei 7 giorni precedenti aveva già scritto sullo stesso ambito di tutela." />
```

- [ ] **Step 3: Lettore dei contenuti**

In `frontend/src/components/reptech/MentionReader.tsx` riga 121 sostituire il testo
`Reiterazione: l'utente aveva già segnalato lo stesso tema nei 7 giorni precedenti`
con l'espressione
```tsx
{m.interlocution.reiteration_same_topic
  ? "Reiterazione: l'utente aveva già scritto a questo ente, sullo stesso argomento, nei 7 giorni precedenti"
  : "Reiterazione: l'utente aveva già scritto a questo ente nei 7 giorni precedenti (altro argomento)"}
```
mantenendo invariati il tag `<p>` e la condizione `m.interlocution.reiteration &&` che lo racchiude.

- [ ] **Step 4: Guida in linea, manuale, guida operativa**

In `backend/app/help/defaults.py:35` e `backend/app/service/manuals/user.md:47` sostituire la frase sulla reiterazione con:

`Reiterazione: lo stesso utente si rivolge di nuovo allo stesso ente entro 7 giorni dall'invio precedente. Il dato «di cui sullo stesso argomento» conta le reiterazioni che riprendono lo stesso ambito di tutela.`

(in `defaults.py` conservare il prefisso `"- ` e il `\n"` finale della riga; in `user.md` conservare il grassetto `**Reiterazione**`).

In `docs/reptech/servizio.md`, in fondo, aggiungere:

```markdown
## Dopo l'aggiornamento che introduce le reiterazioni «sullo stesso argomento»

Le reiterazioni contano ora ogni nuovo invio dello stesso utente allo stesso ente entro 7 giorni,
qualunque sia l'argomento; il dato «di cui sullo stesso argomento» corrisponde al conteggio
precedente. Dopo l'aggiornamento:

1. rilanciare l'arricchimento del progetto (Amministrazione → Arricchimento), che ricostruisce le
   interlocuzioni: finché non viene fatto, il totale mostra solo le reiterazioni sullo stesso argomento;
2. i file degli indicatori dei mesi passati, se prodotti di nuovo, riportano un numero di
   reiterazioni uguale o più alto e una colonna in più (`reiterazioni_stesso_argomento`).
```

Prima di scrivere il punto 1 verificare in `frontend/src/components/reptech/EnrichCard.tsx` e in `nav.ts` dove si trova davvero il comando di arricchimento e usare il nome della voce di menu reale.

- [ ] **Step 5: Verifiche del frontend**

Run: `cd frontend && npx tsc --noEmit -p . && npx vitest run && npm run build`
Expected: nessun errore di tipi, tutte le prove passate, build completata.

- [ ] **Step 6: Prove del backend sui testi**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests -k "help or manual or service"`
Expected: tutte passate (se una prova confronta il testo della guida, aggiornarla alla frase nuova).

- [ ] **Step 7: Commit**

```bash
git add frontend/src/api.ts frontend/src/components/reptech/ReptechSocial.tsx frontend/src/components/reptech/MentionReader.tsx backend/app/help/defaults.py backend/app/service/manuals/user.md docs/reptech/servizio.md
git commit -m "feat: «di cui sullo stesso argomento» in dashboard, lettore, guida e manuale

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

### Task 9: Scenari su risposte, tempi, trasferimento in privato ed esito

**Files:**
- Create: `backend/tests/conformita/test_rf_social_004.py`, `test_rf_social_005.py`, `test_rf_social_007.py`, `test_rf_social_008.py`, `test_rf_dash_soc_009.py`

Questi scenari fissano il comportamento atteso sui confini. Dove un'aspettativa dipende da una decisione del Task 2 (finestre, uno a uno, base delle quote), vale la decisione: si aggiorna il valore atteso e, se serve, si aggiunge il task di correzione.

- [ ] **Step 1: Catena domanda/risposta**

`backend/tests/conformita/test_rf_social_004.py`:

```python
"""Ricostruzione univoca della coppia domanda/risposta."""
from datetime import timedelta

import pytest

from app.reptech.interlocutions import match_responses
from tests.conformita.scenari import G, MIN, T0, ep, il

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-004")
H = timedelta(hours=1)


def test_una_risposta_non_vale_per_due_interlocuzioni():
    casi = [il(1), il(2, quando=T0 + 3 * H)]
    assert match_responses(casi, [ep(10, quando=T0 + 4 * H)]) == {2: (10, "heuristic")}


def test_due_risposte_alla_stessa_interlocuzione_vale_la_prima():
    assert match_responses([il(1)], [ep(10, quando=T0 + 5 * H), ep(11, quando=T0 + H)]) == {1: (11, "heuristic")}


def test_il_legame_dichiarato_dalla_fonte_prevale_sulla_vicinanza():
    risposte = [ep(10, quando=T0 + H), ep(11, padre="E1", quando=T0 + 5 * H, cita=())]
    assert match_responses([il(1, ext="E1")], risposte) == {1: (11, "metadata")}


def test_risposta_precedente_al_post_o_di_altro_ente_non_vale():
    assert match_responses([il(1)], [ep(10, quando=T0 - MIN)]) == {}
    assert match_responses([il(1)], [ep(10, ente="abc")]) == {}


def test_senza_legame_dichiarato_servono_stesso_canale_citazione_e_sette_giorni():
    assert match_responses([il(1)], [ep(10, quando=T0 + 7 * G)]) == {1: (10, "heuristic")}
    assert match_responses([il(1)], [ep(10, quando=T0 + 7 * G + MIN)]) == {}
    assert match_responses([il(1)], [ep(10, canale="Facebook")]) == {}
    assert match_responses([il(1)], [ep(10, cita=("bruno",))]) == {}


def test_risultato_indipendente_dallordine_dei_dati():
    casi = [il(1), il(2, quando=T0 + 3 * H)]
    risposte = [ep(10, quando=T0 + 4 * H), ep(11, quando=T0 + H)]
    atteso = {1: (11, "heuristic"), 2: (10, "heuristic")}
    assert match_responses(casi, risposte) == atteso
    assert match_responses(casi[::-1], risposte[::-1]) == atteso
```

- [ ] **Step 2: Marcatura temporale**

`backend/tests/conformita/test_rf_social_005.py`:

```python
"""Tempi di risposta e di risoluzione ricavati dalle date dei contenuti."""
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-005")


def test_tempi_in_minuti_dalla_data_del_post(db, db_org_id):
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    q = add(db, pid, ds, "@bancaxyz bonifico non arrivato", author="anna", external_id="A1",
            at=datetime(2026, 5, 4, 9, 0, tzinfo=U))
    add(db, pid, ds, "@anna verifichiamo", author="bancaxyz", parent_external_id="A1", external_id="R1",
        at=datetime(2026, 5, 4, 10, 30, tzinfo=U))
    add(db, pid, ds, "@bancaxyz grazie, risolto", author="anna", parent_external_id="R1",
        at=datetime(2026, 5, 5, 9, 0, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "bonifico" in it.text_masked else ("positivo", (), False)))
    run_interlocutions(db, pid)
    r = db.query(Interlocution).filter_by(mention_id=q).one()
    assert r.opened_at.replace(tzinfo=None) == datetime(2026, 5, 4, 9, 0)
    assert r.response_at.replace(tzinfo=None) == datetime(2026, 5, 4, 10, 30)
    assert r.response_minutes == 90.0
    assert r.outcome == "positivo" and r.resolution_minutes == 1440.0      # dall'apertura all'esito
```

- [ ] **Step 3: Trasferimento in privato**

`backend/tests/conformita/test_rf_social_007.py`:

```python
"""Riconoscimento del trasferimento dell'interlocuzione su un canale privato."""
import pytest

from app.reptech.core.outcome import is_private_handoff
from app.reptech.interlocutions import detect_outcomes
from tests.conformita.scenari import ep, il

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-007")


@pytest.mark.parametrize("testo", [
    "@anna ci scriva in DM", "@anna le abbiamo scritto in privato", "@anna ci mandi un messaggio privato",
    "@anna scriva una e-mail a assistenza@bancaxyz.example", "@anna chiami il numero verde 800 000 000",
])
def test_formule_di_trasferimento_riconosciute(testo):
    assert is_private_handoff(testo)


@pytest.mark.parametrize("testo", [
    "@anna verifichiamo e le rispondiamo qui", "@anna ci dispiace per il disagio", "", None,
])
def test_risposte_pubbliche_non_sono_trasferimenti(testo):
    assert not is_private_handoff(testo)


def test_trasferimento_senza_seguito_pubblico_da_esito_in_privato():
    o = detect_outcomes([il(1, ext="E1")], {1: (10, "metadata")}, [ep(10, testo="@anna ci scriva in DM")], [], {})
    assert o[1]["outcome"] == "in_privato" and o[1]["private_handoff"] is True
```

- [ ] **Step 4: Risoluzione**

`backend/tests/conformita/test_rf_social_008.py`:

```python
"""Intento risolutivo dell'ente e soddisfazione dell'utente dopo la risposta."""
from datetime import timedelta

import pytest

from app.reptech.core.outcome import entity_signal, user_signal
from app.reptech.interlocutions import detect_outcomes
from tests.conformita.scenari import G, MIN, T0, ep, il, up

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-008")
RISP = T0 + timedelta(hours=2)


def _esito(successivi, risposte=None, reiterazioni=None):
    return detect_outcomes([il(1, ext="E1")], {1: (10, "metadata")},
                           risposte or [ep(10, ext="R10")], successivi, reiterazioni or {})[1]


def test_soddisfazione_dichiarata_dallutente():
    assert user_signal("grazie mille, tutto risolto", None) == "positivo"
    assert _esito([up(20, padre="R10")])["outcome"] == "positivo"


def test_la_negazione_prevale_sulla_parola_di_risoluzione():
    assert user_signal("non è stato risolto niente", "neutro") == "negativo"
    assert _esito([up(20, testo="ancora nulla, non è risolto", padre="R10")])["outcome"] == "negativo"


def test_conferma_dellente_vale_le_scuse_no():
    assert entity_signal("@anna siamo lieti che sia tutto risolto") == "positivo"
    assert entity_signal("@anna grazie per la segnalazione, ci scusiamo") is None


def test_vale_il_primo_segnale_decisivo_dopo_la_risposta():
    seguiti = [up(20, testo="ok", quando=RISP + timedelta(hours=1)),
               up(21, testo="ancora nulla", quando=RISP + timedelta(hours=2)),
               up(22, quando=RISP + timedelta(hours=3))]
    assert _esito(seguiti)["mention_id"] == 21


def test_finestra_di_quattordici_giorni_dalla_risposta():
    assert _esito([up(20, quando=RISP + 14 * G)])["outcome"] == "positivo"
    assert _esito([up(20, quando=RISP + 14 * G + MIN)])["outcome"] == "non_determinato"
    assert _esito([up(20, quando=RISP - MIN)])["outcome"] == "non_determinato"      # prima della risposta


def test_riapertura_sullo_stesso_argomento_e_negativa():
    assert _esito([up(20, testo="conto", giudizio="neutro")], reiterazioni={20: 1})["outcome"] == "negativo"


def test_senza_risposta_non_ce_esito():
    assert detect_outcomes([il(1)], {}, [ep(10)], [up(20)], {}) == {}
```

- [ ] **Step 5: Quote di risposta e di esito**

`backend/tests/conformita/test_rf_dash_soc_009.py`:

```python
"""Quota di esplicite con risposta e quota di esiti positivi sulle interlocuzioni con risposta."""
import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import interloc, riga

pytestmark = pytest.mark.requisito("RF-WEB-DASH-SOC-OBB-009")


def _caso():
    righe = [riga(n, interlocuzione=True) for n in (1, 2, 3, 4)] + \
            [riga(5, menzione="implicit", interlocuzione=True)]
    inter = {1: interloc(1, risposta=11, minuti=60.0, esito="positivo", minuti_risoluzione=120.0),
             2: interloc(2, risposta=12, minuti=180.0, esito="negativo"),
             3: interloc(3, risposta=13, minuti=30.0, esito="in_privato", privato=True),
             4: interloc(4),
             5: interloc(5, risposta=15, minuti=600.0, esito="positivo", minuti_risoluzione=480.0)}
    return righe, inter


def test_quota_di_esplicite_con_risposta_e_tempo_medio():
    i = ra.social(*_caso())["interlocutions"]
    assert (i["explicit"], i["explicit_answered"], i["explicit_answered_pct"]) == (4, 3, 75.0)
    assert i["avg_first_response_minutes"] == 90.0               # (60 + 180 + 30) / 3, sole esplicite


def test_quota_di_esito_positivo_sulle_interlocuzioni_con_risposta():
    i = ra.social(*_caso())["interlocutions"]
    assert (i["answered"], i["resolved"], i["resolved_pct"]) == (4, 2, 50.0)
    assert i["avg_resolution_minutes"] == 300.0                  # (120 + 480) / 2
    assert i["outcomes"] == {"positivo": 2, "negativo": 1, "in_privato": 1, "non_determinato": 0}


def test_nessuna_interlocuzione_nessuna_divisione_per_zero():
    i = ra.social([], {})["interlocutions"]
    assert (i["explicit_answered_pct"], i["resolved_pct"], i["avg_first_response_minutes"]) == (None, None, None)
```

- [ ] **Step 6: Eseguire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita`
Expected: tutte passate. Ogni prova che fallisce è una differenza tra regola attesa e motore: si classifica (errore chiaro → correzione in un task aggiunto; ambiguità → domanda all'utente) prima di toccare la prova o il codice. Non si adatta mai l'aspettativa al codice senza una decisione registrata.

- [ ] **Step 7: Commit**

```bash
git add backend/tests/conformita/test_rf_social_004.py backend/tests/conformita/test_rf_social_005.py backend/tests/conformita/test_rf_social_007.py backend/tests/conformita/test_rf_social_008.py backend/tests/conformita/test_rf_dash_soc_009.py
git commit -m "test: scenari di conformità su risposte, tempi, trasferimento in privato ed esito

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

### Task 10: Scenari sugli indicatori dei post

**Files:**
- Create: `backend/tests/conformita/test_rf_social_012.py`, `test_rf_social_013.py`, `test_rf_social_014.py`

- [ ] **Step 1: Post verso l'ente**

`backend/tests/conformita/test_rf_social_012.py`:

```python
"""Indicatori sui post verso l'ente, con evidenza degli utenti privati."""
import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-012")


def _righe():
    return [riga(1, privato=True, giudizio="negativo", score=-0.8, argomento="conti"),
            riga(2, giudizio="negativo", score=-0.4, argomento="conti"),
            riga(3, menzione="implicit", privato=True, giudizio="negativo", score=-0.6, argomento="truffe"),
            riga(4, menzione="implicit", privato=True, giudizio="positivo", score=0.6, argomento="app"),
            riga(5, ruolo="ente"),                                   # non è un post di utenti
            riga(6, tipo="news", giudizio="negativo", score=-1.0)]   # non è un post


def test_numero_di_post_con_evidenza_dei_privati():
    p = ra.social(_righe(), {})["posts"]
    assert (p["total"], p["private"]) == (4, 3)
    assert (p["explicit"], p["explicit_private"]) == (2, 1)
    assert (p["implicit"], p["implicit_private"], p["implicit_pct"]) == (2, 2, 50.0)


def test_score_medio_con_evidenza_dei_privati():
    p = ra.social(_righe(), {})["posts"]
    assert p["avg_score"] == -0.3                                 # (-0.8 - 0.4 - 0.6 + 0.6) / 4
    assert p["avg_score_private"] == -0.27                        # (-0.8 - 0.6 + 0.6) / 3


def test_argomenti_piu_diffusi_con_evidenza_dei_privati():
    p = ra.social(_righe(), {})["posts"]
    assert [(t["topic"], t["count"]) for t in p["topics"]] == [("conti", 2), ("app", 1), ("truffe", 1)]
    assert [(t["topic"], t["count"]) for t in p["topics_private"]] == [("app", 1), ("conti", 1), ("truffe", 1)]
```

- [ ] **Step 2: Repost e like**

`backend/tests/conformita/test_rf_social_013.py`:

```python
"""Repost e like dei post verso l'ente, per tipo di menzione e con evidenza dei privati."""
import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-013")


def _pop():
    righe = [riga(1, privato=True, like=4, repost=2), riga(2, like=0, repost=1),
             riga(3, menzione="implicit", privato=True, like=2, repost=0),
             riga(4, menzione="implicit", privato=True, like=10, repost=3),
             riga(5, menzione="implicit", like=None, repost=None)]
    return ra.social(righe, {})["posts"]["popularity"]


def _tot(p, chiave):
    return p[chiave]["reposts"]["total"], p[chiave]["likes"]["total"]


def test_totali_per_menzione_esplicita_e_implicita():
    p = _pop()
    assert _tot(p, "explicit") == (3, 4) and _tot(p, "explicit_private") == (2, 4)
    assert _tot(p, "implicit") == (3, 12) and _tot(p, "implicit_private") == (3, 12)


def test_medie_per_post():
    p = _pop()
    assert (p["all"]["reposts"]["avg"], p["all"]["likes"]["avg"]) == (1.2, 3.2)          # 6/5 e 16/5
    assert (p["private"]["reposts"]["avg"], p["private"]["likes"]["avg"]) == (1.67, 5.33)  # 5/3 e 16/3
```

Il quinto post non ha conteggi: nel calcolo attuale vale zero e abbassa la media (punto 11 del Task 1). Se la decisione è diversa, cambiano i valori attesi di `all`.

- [ ] **Step 3: Post dell'ente**

`backend/tests/conformita/test_rf_social_014.py`:

```python
"""Indicatori sui post pubblicati dall'ente."""
import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import interloc, riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-014")


def test_post_dellente_verso_utenti_risposte_a_privati_repost_e_citazioni():
    righe = [riga(1, privato=True, interlocuzione=True),
             riga(10, ruolo="ente"),                                   # comunicazione generale
             riga(11, ruolo="ente", padre="E1"),                       # risposta a un post
             riga(12, ruolo="ente", cita_utente=True),                 # cita un utente
             riga(13, ruolo="ente", e_repost=True),                    # repost
             riga(14, ruolo="ente")]                                   # risposta abbinata al post 1
    e = ra.social(righe, {1: interloc(1, risposta=14, minuti=10.0)})["entity_posts"]
    assert e["total"] == 5
    assert (e["to_users"], e["to_users_pct"]) == (3, 60.0)            # 11, 12, 14
    assert e["replies_to_private"] == 1                               # 14
    assert (e["no_repost"], e["reposts"]) == (4, 1)
    assert e["citing_users"] == 1
```

- [ ] **Step 4: Eseguire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita`
Expected: tutte passate; per ogni fallimento vale la regola dello Step 6 del Task 9.

- [ ] **Step 5: Commit**

```bash
git add backend/tests/conformita/test_rf_social_012.py backend/tests/conformita/test_rf_social_013.py backend/tests/conformita/test_rf_social_014.py
git commit -m "test: scenari di conformità sugli indicatori dei post, repost/like e post dell'ente

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

### Task 11: Scenari su perimetro, interlocuzioni, argomenti, sentiment e dimensioni

**Files:**
- Create: `backend/tests/conformita/test_rf_social_002.py`, `_003.py`, `_009.py`, `_010.py`, `_011.py`

Questi cinque requisiti toccano `exclusions`, `enrich`, `core/sources` e `classifier`, che vengono letti per intero nel Task 1: le chiamate esatte si ricavano da quella lettura e dalle prove esistenti (`tests/test_reptech_exclusions.py`, `tests/test_reptech_enrich_entities.py`, `tests/test_reptech_classifier.py`, `tests/test_reptech_interlocutions.py::test_run_stages_end_to_end`). Ogni file usa `pytestmark = pytest.mark.requisito("<codice>")` e la stessa struttura della prova di catena del Task 6 (progetto di prova, dizionari, contenuti con `add`, esecuzione degli stadi, asserzioni sulle righe).

- [ ] **Step 1: RF-SOCIAL-OBB-002 — contenuti di interesse**

Casi, con risultato atteso:
1. post di un utente che cita l'account di un ente del Dizionario → nel perimetro, `target_entity` = ente;
2. post dell'account dell'ente → nel perimetro, `author_role == "ente"`;
3. post che non nomina alcun ente → fuori da `fetch_rows`;
4. post sponsorizzato che nomina l'ente → `excluded_reason` valorizzato, assente da `fetch_rows`, assente dalle interlocuzioni anche se etichettato come tale;
5. post marcato spam → assente da `fetch_rows`.

- [ ] **Step 2: RF-SOCIAL-OBB-003 — interlocuzioni esplicite e implicite**

Casi:
1. post con `@account` dell'ente ed etichetta di interlocuzione → `Interlocution.kind == "explicit"`;
2. post che contiene solo il nome dell'ente ed etichetta di interlocuzione → `kind == "implicit"`;
3. post con `@account` ma non etichettato come interlocuzione → nessuna riga in `interlocution`, conteggiato tra i post espliciti;
4. post con account e nome insieme → `explicit`;
5. post dell'ente → mai interlocuzione.

- [ ] **Step 3: RF-SOCIAL-OBB-009 — argomenti**

Casi (a valle delle etichette):
1. `analytics.social` restituisce la ripartizione per argomento del Dizionario Tematico sia per i post sia per le sole interlocuzioni, ordinata per frequenza, con «nessun argomento» in fondo;
2. la ripartizione per argomenti generali (`general_topics`) è presente per post e interlocuzioni quando esiste una run attiva (riga con `topic_general` valorizzato e dizionario `general` passato);
3. le stesse ripartizioni calcolate su un solo ente contengono solo i contenuti di quell'ente.

- [ ] **Step 4: RF-SOCIAL-OBB-010 — giudizio e score**

Casi:
1. ogni post classificato ha giudizio in uno dei cinque valori e score con al più due cifre decimali (classificatore di prova che restituisce `-0.456` → salvato `-0.46`, se l'arrotondamento è previsto al salvataggio; altrimenti è un errore chiaro o una domanda secondo il punto 13 del Task 1);
2. `_sentiment_split` restituisce sempre le cinque classi, anche a zero;
3. lo score medio di un insieme è la media aritmetica degli score, arrotondata a due decimali.

- [ ] **Step 5: RF-SOCIAL-OBB-011 — dimensioni di ogni post**

Caso unico: per un post di utente e uno di interlocuzione, dopo gli stadi, la riga di `fetch_rows` espone ente (`target_entity`), giudizio e score, argomento (`topic_primary`), fonte (`channel`) e lingua (`language`), tutti valorizzati.

- [ ] **Step 6: Eseguire e classificare**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita`
Expected: tutte passate; per ogni fallimento vale la regola dello Step 6 del Task 9.

- [ ] **Step 7: Commit**

```bash
git add backend/tests/conformita/test_rf_social_002.py backend/tests/conformita/test_rf_social_003.py backend/tests/conformita/test_rf_social_009.py backend/tests/conformita/test_rf_social_010.py backend/tests/conformita/test_rf_social_011.py
git commit -m "test: scenari di conformità su perimetro, interlocuzioni, argomenti, sentiment e dimensioni

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

### Task 12: Ricalcolo indipendente sui dati dimostrativi

**Files:**
- Create: `backend/tests/conformita/ricalcolo.py`, `backend/tests/conformita/test_ricalcolo_demo.py`

- [ ] **Step 1: Scrivere il secondo calcolo**

`backend/tests/conformita/ricalcolo.py`:

```python
"""Secondo calcolo degli indicatori social, indipendente dal motore.

Non importa nulla da analytics, indicators, annual, interlocutions: legge le righe grezze e conta
con cicli semplici. Le chiavi del risultato sono i nomi delle colonne del file degli indicatori.
Risposte ed esiti si leggono dalla tabella `interlocution` (la loro validità è verificata a parte
da `controlla_risposte`); le reiterazioni si ricostruiscono dai post.
"""
from __future__ import annotations

from datetime import timedelta, timezone

from app.models import Interlocution, Mention, MentionEnrichment

SETTE_GIORNI = timedelta(days=7)


def _utc(dt):
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _nome(h):
    return (h or "").strip().lstrip("@").lower()


def _media(valori):
    v = [x for x in valori if x is not None]
    return round(sum(v) / len(v), 2) if v else None


def _quota(a, b):
    return round(100.0 * a / b, 1) if b else None


def contenuti(db, pid):
    """Contenuti del dataset di interesse: (mention, arricchimento)."""
    out = []
    q = (db.query(Mention, MentionEnrichment)
         .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
         .filter(Mention.project_id == pid))
    for m, e in q:
        if m.spam is True or e.excluded_reason is not None or e.target_entity is None:
            continue
        if e.author_role != "ente" and m.is_duplicate is True:
            continue
        out.append((m, e))
    return out


def mesi(coppie):
    return sorted({m.published_at.strftime("%Y-%m") for m, _ in coppie if m.published_at})


def reiterazioni(coppie):
    """(tutte, stesso argomento): id dei post che riaprono verso lo stesso ente entro 7 giorni."""
    cand = [(m.id, _nome(m.author_handle), e.target_entity, _utc(m.published_at), e.topic_primary)
            for m, e in coppie
            if e.source_type == "post" and e.author_role == "utente" and e.is_interlocution]
    tutte, stesso = set(), set()
    for ida, ua, ea, ta, aa in cand:
        if not ua or ta is None:
            continue
        for idb, ub, eb, tb, ab in cand:
            if idb == ida or ub != ua or eb != ea or tb is None:
                continue
            if timedelta(0) < ta - tb <= SETTE_GIORNI:
                tutte.add(ida)
                if aa == ab:
                    stesso.add(ida)
    return tutte, stesso


def social(db, pid, mese, ente=None):
    tutti = contenuti(db, pid)
    reit, reit_arg = reiterazioni(tutti)
    tab = {i.mention_id: i for i in db.query(Interlocution).filter(Interlocution.project_id == pid)}
    nel_mese = [(m, e) for m, e in tutti
                if m.published_at is not None and m.published_at.strftime("%Y-%m") == mese
                and (ente is None or e.target_entity == ente)]
    utenti = [(m, e) for m, e in nel_mese if e.source_type == "post" and e.author_role == "utente"]
    privati = [(m, e) for m, e in utenti if e.is_private_user]
    espl = [(m, e) for m, e in utenti if e.mention_kind == "explicit"]
    impl = [(m, e) for m, e in utenti if e.mention_kind == "implicit"]
    ils = [(m, e) for m, e in utenti if e.is_interlocution]
    ils_espl = [(m, e) for m, e in ils if e.mention_kind == "explicit"]
    con_risp = [tab[m.id] for m, _ in ils if m.id in tab and tab[m.id].response_mention_id]
    espl_risp = [tab[m.id] for m, _ in ils_espl if m.id in tab and tab[m.id].response_mention_id]
    positivi = [i for i in con_risp if i.outcome == "positivo"]
    dell_ente = [(m, e) for m, e in nel_mese if e.source_type == "post" and e.author_role == "ente"]
    return {
        "post_utenti": len(utenti), "post_utenti_privati": len(privati),
        "post_espliciti": len(espl), "post_impliciti": len(impl),
        "post_espliciti_privati": sum(1 for _, e in espl if e.is_private_user),
        "post_impliciti_privati": sum(1 for _, e in impl if e.is_private_user),
        "quota_impliciti_pct": _quota(len(impl), len(utenti)),
        "score_medio_post": _media(e.sentiment_score for _, e in utenti),
        "score_medio_privati": _media(e.sentiment_score for _, e in privati),
        "interlocuzioni": len(ils), "interlocuzioni_esplicite": len(ils_espl),
        "interlocuzioni_implicite": len(ils) - len(ils_espl),
        "reiterazioni": sum(1 for m, _ in ils if m.id in reit),
        "reiterazioni_stesso_argomento": sum(1 for m, _ in ils if m.id in reit_arg),
        "reiterazioni_pct": _quota(sum(1 for m, _ in ils if m.id in reit), len(ils)),
        "esplicite_con_risposta": len(espl_risp),
        "esplicite_con_risposta_pct": _quota(len(espl_risp), len(ils_espl)),
        "tempo_medio_prima_risposta_min": _media(i.response_minutes for i in espl_risp),
        "interlocuzioni_con_risposta": len(con_risp),
        "esito_positivo": len(positivi), "esito_positivo_pct": _quota(len(positivi), len(con_risp)),
        "tempo_medio_risoluzione_min": _media(i.resolution_minutes for i in positivi),
        "score_medio_interlocuzioni": _media(e.sentiment_score for _, e in ils),
        "repost_totali": sum(m.shares or 0 for m, _ in utenti),
        "like_totali": sum(m.likes or 0 for m, _ in utenti),
        "repost_medi": round(sum(m.shares or 0 for m, _ in utenti) / len(utenti), 2) if utenti else None,
        "like_medi": round(sum(m.likes or 0 for m, _ in utenti) / len(utenti), 2) if utenti else None,
        "repost_interlocuzioni": sum(m.shares or 0 for m, _ in ils),
        "like_interlocuzioni": sum(m.likes or 0 for m, _ in ils),
        "post_ente": len(dell_ente),
        "post_ente_senza_repost": sum(1 for _, e in dell_ente if not e.is_repost),
        "post_ente_citazione_utente": sum(1 for _, e in dell_ente if e.mentions_user),
        "utenti_distinti": len({(m.author_handle or "").strip() for m, _ in utenti} - {""}),
    }


def controlla_risposte(db, pid):
    """Elenco di anomalie nell'abbinamento domanda/risposta (vuoto = tutto coerente)."""
    per_id = {m.id: (m, e) for m, e in
              db.query(Mention, MentionEnrichment)
              .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
              .filter(Mention.project_id == pid)}
    righe = db.query(Interlocution).filter(Interlocution.project_id == pid).all()
    problemi, usate = [], {}
    for i in righe:
        if not i.response_mention_id:
            continue
        dom, risp = per_id.get(i.mention_id), per_id.get(i.response_mention_id)
        if dom is None or risp is None:
            problemi.append((i.mention_id, "contenuto mancante"))
            continue
        (dm, _), (rm, re_) = dom, risp
        if i.response_mention_id in usate:
            problemi.append((i.mention_id, f"risposta già usata da {usate[i.response_mention_id]}"))
        usate[i.response_mention_id] = i.mention_id
        if re_.author_role != "ente" or re_.author_entity != i.entity_key:
            problemi.append((i.mention_id, "la risposta non è dell'ente interpellato"))
        td, tr = _utc(dm.published_at), _utc(rm.published_at)
        if td is None or tr is None or tr <= td:
            problemi.append((i.mention_id, "la risposta non segue la domanda"))
            continue
        atteso = round((tr - td).total_seconds() / 60, 1)
        if i.response_minutes != atteso:
            problemi.append((i.mention_id, f"minuti {i.response_minutes} invece di {atteso}"))
        if i.match_method == "heuristic":
            if tr - td > SETTE_GIORNI:
                problemi.append((i.mention_id, "abbinamento per vicinanza oltre 7 giorni"))
            if (dm.channel or "").strip().lower() != (rm.channel or "").strip().lower():
                problemi.append((i.mention_id, "abbinamento per vicinanza su canali diversi"))
            if _nome(dm.author_handle) not in (rm.text or "").lower():
                problemi.append((i.mention_id, "abbinamento per vicinanza senza citazione dell'utente"))
    return problemi
```

- [ ] **Step 2: Scrivere il confronto**

`backend/tests/conformita/test_ricalcolo_demo.py`:

```python
"""Confronto tra il secondo calcolo e il motore sui dati dimostrativi, per ente e per mese."""
import sys
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from tests.conformita import ricalcolo

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "ml"))
from reptech_ml.demo_seed import seed  # noqa: E402

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-015")


@pytest.fixture
def demo(client, db, db_engine, monkeypatch):
    from app.api import reptech_jobs
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    out = seed(client, name="Demo conformità", users=120, months=6, wait=True, timeout=120, log=lambda *_: None)
    assert out["enrich"]["status"] == "done"
    return out["project_id"]


def test_file_degli_indicatori_coincide_con_il_ricalcolo(demo, db):
    from app.reptech import indicators
    differenze = []
    mesi = ricalcolo.mesi(ricalcolo.contenuti(db, demo))
    assert len(mesi) >= 4
    for mese in mesi:
        _, righe, _ = indicators.build(db, demo, "social", mese)
        for r in righe:
            ente = None if r["ente"] == indicators.SYSTEM_KEY else r["ente"]
            atteso = ricalcolo.social(db, demo, mese, ente)
            for chiave, valore in atteso.items():
                if r[chiave] != (pytest.approx(valore, abs=0.011) if isinstance(valore, float) else valore):
                    differenze.append((mese, r["ente"], chiave, r[chiave], valore))
    assert not differenze, "\n".join(f"{m} {e} {k}: motore={a} ricalcolo={b}" for m, e, k, a, b in differenze[:40])


def test_dashboard_coincide_con_il_file_degli_indicatori(demo, db, client):
    from app.reptech import indicators
    mese = ricalcolo.mesi(ricalcolo.contenuti(db, demo))[-2]
    _, righe, _ = indicators.build(db, demo, "social", mese)
    sistema = next(r for r in righe if r["ente"] == indicators.SYSTEM_KEY)
    s = client.get(f"/projects/{demo}/reptech/social", params={"period": mese}).json()
    assert s["posts"]["total"] == sistema["post_utenti"]
    assert s["interlocutions"]["total"] == sistema["interlocuzioni"]
    assert s["interlocutions"]["reiterations"] == sistema["reiterazioni"]
    assert s["interlocutions"]["reiterations_same_topic"] == sistema["reiterazioni_stesso_argomento"]
    assert s["interlocutions"]["explicit_answered"] == sistema["esplicite_con_risposta"]
    assert s["interlocutions"]["resolved"] == sistema["esito_positivo"]


def test_abbinamento_delle_risposte_coerente(demo, db):
    assert ricalcolo.controlla_risposte(db, demo) == []


def test_i_dati_dimostrativi_esercitano_i_casi_che_contano(demo, db):
    tutte, stesso = ricalcolo.reiterazioni(ricalcolo.contenuti(db, demo))
    assert tutte and stesso and stesso <= tutte
```

Il parametro `period` (formato `AAAA-MM`) è il campo omonimo di `ReptechFilters` in `backend/app/reptech/analytics.py`.

- [ ] **Step 3: Eseguire**

Run: `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings tests/conformita/test_ricalcolo_demo.py`
Expected: 4 passate.

Se `test_i_dati_dimostrativi_esercitano_i_casi_che_contano` fallisce perché i dati generati non contengono reiterazioni su argomento diverso, il confronto resta valido ma non esercita la differenza tra le due letture: annotarlo nel resoconto e non modificare il generatore senza chiedere.

- [ ] **Step 4: Trattare ogni differenza**

Per ogni riga stampata da `test_file_degli_indicatori_coincide_con_il_ricalcolo`:
1. riprodurla su un ente e un mese; stabilire quale dei due calcoli segue il requisito;
2. se sbaglia il ricalcolo: correggerlo;
3. se sbaglia il motore con testo univoco: scenario che fallisce nel file del requisito, correzione, commit separato, voce nel resoconto con valore prima e dopo;
4. se il testo non decide (esempio atteso: punto 3 del Task 1, post spam o duplicati come «precedente» di una reiterazione): domanda all'utente; fino alla decisione la differenza resta aperta e la prova rossa.

- [ ] **Step 5: Commit**

```bash
git add backend/tests/conformita/ricalcolo.py backend/tests/conformita/test_ricalcolo_demo.py
git commit -m "test: ricalcolo indipendente degli indicatori social sui dati dimostrativi

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

### Task 13: Chiusura della consegna

**Files:**
- Create (fuori repo): `/private/tmp/claude-501/s/293142558060/scratchpad/verifica/resoconto-consegna-1.md`

- [ ] **Step 1: Prove complete del backend**

Run (in background, con registro): `cd backend && ../.venv/bin/python -m pytest -q -p no:warnings > /private/tmp/claude-501/s/293142558060/scratchpad/verifica/pytest-consegna-1.log 2>&1; echo "exit=$?" >> /private/tmp/claude-501/s/293142558060/scratchpad/verifica/pytest-consegna-1.log`
Expected: `exit=0`.

- [ ] **Step 2: Prove complete del frontend**

Run: `cd frontend && npx vitest run && npx tsc --noEmit -p . && npm run build`
Expected: tutto passato.

- [ ] **Step 3: Tabella di tracciabilità**

Run: `cd backend && ../.venv/bin/python -m tests.conformita.tracciabilita`
Expected: 15 righe (RF-SOCIAL-OBB-002…015 e RF-WEB-DASH-SOC-OBB-009), tutte `ok`, codice di uscita 0. Una riga `SENZA PROVE` o `FALLITO` impedisce la chiusura.

- [ ] **Step 4: Controllo a schermo**

Avviare backend e frontend propri (porte libere, database temporaneo), caricare i dati dimostrativi, aprire Social: verificare che «Reiterazioni» mostri il totale e «di cui … sullo stesso argomento», che il numero «di cui» non superi il totale, e che il lettore di un'interlocuzione reiterata mostri la frase giusta. Scaricare il file degli indicatori social di un mese e controllare le due colonne. Al termine fermare solo i processi avviati qui ed eliminare il database temporaneo.

- [ ] **Step 5: Resoconto**

In `resoconto-consegna-1.md`: tabella di tracciabilità; elenco degli errori corretti (requisito, cosa faceva, cosa fa ora, numeri prima e dopo sui dati dimostrativi); elenco delle interpretazioni decise; differenze rimaste aperte; verifiche non eseguite (per esempio migrazione su PostgreSQL non raggiungibile); limiti (dati generati, nessun flusso reale).

- [ ] **Step 6: Consegna all'utente**

Messaggio con: esito delle prove, tabella, errori corretti, interpretazioni, ciò che resta aperto, e la domanda se procedere con la consegna 2 (news). Nessun push, nessuna unione su `main`.
