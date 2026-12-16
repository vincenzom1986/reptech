"""Classificazione testi (prova RDI) dentro il prodotto: impostazioni, anteprima, coda, esecuzione.

Il motore è `app.reptech.core.rdi` (lo stesso della riga di comando). Qui c'è solo ciò che lega il
motore al DB: le impostazioni per organizzazione (descritte da `SCHEMA`, che l'interfaccia mostra
così com'è), i giri in coda consumati dal worker ML, l'avanzamento, lo zip dei risultati.

L'anteprima non richiede sklearn/torch: gira anche nell'immagine web.
"""
from __future__ import annotations

import io
import logging
import re
import os
import socket
import tempfile
import threading
import time
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import AiConfig, RdiRun, RdiSettings, WorkerHeartbeat

logger = logging.getLogger("reptech.rdi")

MAX_FILE_BYTES = 20 * 1024 * 1024
STALE_HEARTBEAT_SECONDS = 120
LIVE_LLM_SECONDS = 5.0          # aggiornamento dei contatori LLM dal vivo fra un passo e l'altro del runner
RUN_BEAT_SECONDS = 30.0         # battito del giro in corso, anche durante i passi lunghi senza avanzamento
ORPHAN_SECONDS = 300            # giro senza battito da tanto: il worker che lo eseguiva non c'è più
MAX_RESUMES = 2                 # riprese automatiche; oltre, il giro si chiude come fallito
ACTIVE = ("queued", "running", "cancel_requested")

EMBEDDINGS = [
    # ordine = preferenza; il primo è il predefinito. Misure sul set di sviluppo realistico (solo motori locali):
    # te3-large S 8,3 / T 10; e5-large S 8,0 / T 10; bge-m3 7,7 / 10; qwen3-0.6B 7,3 / 9,5; MiniLM 6,7 / 9,5
    {"value": "intfloat/multilingual-e5-large", "label": "E5 multilingue large (consigliato in locale, incluso "
                                                     "nell'immagine; ripiego automatico se l'embedding via API cade)"},
    {"value": "paraphrase-multilingual-MiniLM-L12-v2", "label": "MiniLM multilingue (il più veloce, meno accurato)"},
    {"value": "paraphrase-multilingual-mpnet-base-v2", "label": "MPNet multilingue (più accurato, va scaricato)"},
    {"value": "intfloat/multilingual-e5-base", "label": "E5 multilingue base (forte sull'italiano)"},
    {"value": "BAAI/bge-m3", "label": "BGE-M3 (molto accurato, il più lento)"},
    {"value": "intfloat/multilingual-e5-large-instruct", "label": "E5 large instruct (tra i più forti in locale)"},
    {"value": "Qwen/Qwen3-Embedding-0.6B", "label": "Qwen3 Embedding 0.6B (tra i più forti in locale)"},
    {"value": "azure/text-embedding-3-large", "label": "Azure AI Foundry: text-embedding-3-large (il più accurato; "
                                                     "API, deployment con lo stesso nome, stessa chiave dell'LLM)"},
    {"value": "", "label": "Nessuno: solo TF-IDF (più veloce, nessun modello da caricare)"},
]
AZURE_DEFAULT_API_VERSION = "2025-04-01-preview"   # accetta reasoning_effort (GPT-6); provata su Foundry
REASONING = [
    {"value": "", "label": "Non inviato (modelli senza ragionamento, es. gpt-4.1)"},
    {"value": "none", "label": "Nessuno: il più veloce (GPT-6 Sol, Luna, Terra)"},
    {"value": "low", "label": "Basso"},
    {"value": "medium", "label": "Medio (più lento)"},
    {"value": "high", "label": "Alto (molto più lento)"},
]
ENGINES = [
    {"value": "auto", "label": "Automatico: locale e LLM in gara, vince il migliore in validazione"},
    {"value": "local", "label": "Solo modelli locali"},
    {"value": "llm", "label": "Solo LLM (il locale resta come ripiego sui post senza risposta)"},
]

# Ogni voce è autodescrittiva: l'interfaccia la mostra senza conoscerla.
SCHEMA: list[dict] = [
    {"key": "llm_model", "group": "Modello linguistico (LLM)", "type": "model", "default": "",
     "label": "Modello LLM",
     "description": "Modello usato dai motori LLM e per dare un nome ai topic. Per Azure AI Foundry: "
                    "azure/<deployment> (modelli OpenAI) oppure azure_ai/<modello>. Vuoto = nessun LLM, solo motori locali."},
    {"key": "azure_api_base", "group": "Modello linguistico (LLM)", "type": "text", "default": "",
     "label": "Endpoint Azure AI Foundry",
     "description": "URL della risorsa, es. https://<risorsa>.openai.azure.com oppure l'endpoint v1 "
                    "https://<risorsa>.services.ai.azure.com (anche incollato con /openai/v1/responses: si ripulisce). Vuoto = variabile AZURE_API_BASE "
                    "(o AZURE_AI_API_BASE) del server. La chiave si inserisce in Modelli AI › Connessioni."},
    {"key": "azure_api_version", "group": "Modello linguistico (LLM)", "type": "text", "default": "",
     "label": "Versione API Azure",
     "description": "Vuoto = 2025-04-01-preview se l'endpoint è impostato (serve ai modelli GPT-6), "
                    "altrimenti la variabile AZURE_API_VERSION del server."},
    {"key": "llm_reasoning_effort", "group": "Modello linguistico (LLM)", "type": "select", "default": "",
     "options": REASONING, "label": "Livello di ragionamento",
     "description": "Solo per i modelli a ragionamento (GPT-6 Sol e simili): con un livello impostato la temperatura "
                    "non si invia. «Nessuno» è il più veloce; livelli alti allungano molto il giro."},
    {"key": "llm_timeout", "group": "Modello linguistico (LLM)", "type": "number", "default": 90, "min": 10, "max": 300,
     "label": "Timeout per chiamata (secondi)",
     "description": "Oltre questo tempo la chiamata fallisce; il lotto viene diviso e ritentato, poi si ripiega sul locale."},
    {"key": "llm_concurrency", "group": "Modello linguistico (LLM)", "type": "number", "default": 8, "min": 1, "max": 32,
     "label": "Chiamate in parallelo",
     "description": "Più chiamate = giro più rapido, ma più rischio di limiti di frequenza (429) del deployment."},
    {"key": "llm_batch_size", "group": "Modello linguistico (LLM)", "type": "number", "default": 10, "min": 1, "max": 30,
     "label": "Post per chiamata",
     "description": "Post classificati in una sola richiesta. Lotti grandi costano meno; lotti piccoli sono più robusti."},
    {"key": "sentiment_engine", "group": "Motori", "type": "select", "default": "auto", "options": ENGINES,
     "label": "Task 1 — sentiment",
     "description": "In automatico il motore si sceglie con la validazione incrociata sul training, con l'obiettivo dei punti di gara."},
    {"key": "topic_engine", "group": "Motori", "type": "select", "default": "auto", "options": ENGINES,
     "label": "Task 2 — topic analysis",
     "description": "Come per il sentiment. La tassonomia (propagazione, massimo 5 topic) è applicata in ogni caso."},
    {"key": "llm_topic_names", "group": "Motori", "type": "bool", "default": True,
     "label": "Task 3 — nomi dei topic dall'LLM",
     "description": "Il nome è ricavato dalle sole parole chiave del modello; le parole chiave restano quelle del modello."},
    {"key": "embedding_model", "group": "Modelli locali", "type": "select", "default": EMBEDDINGS[0]["value"],
     "options": EMBEDDINGS, "label": "Modello di embedding",
     "description": "Rappresentazione dei testi per classificatori, esempi simili all'LLM e topic modeling. Se non si "
                    "carica, il giro prosegue con il solo TF-IDF."},
    {"key": "tm_sizes", "group": "Topic modeling", "type": "text", "default": "5,10,15",
     "label": "Dimensioni minime dei cluster da provare",
     "description": "Valori separati da virgola: si sceglie quello con coerenza e diversità migliori."},
    {"key": "review_margin", "group": "Revisione", "type": "number", "default": 15, "min": 0, "max": 50,
     "label": "Sentiment: margine minimo (centesimi)",
     "description": "Un post è da rivedere se le due classi più probabili distano meno di così (15 = 0,15) oppure se "
                    "modello locale e LLM non concordano."},
    {"key": "review_band", "group": "Revisione", "type": "number", "default": 15, "min": 0, "max": 50,
     "label": "Topic: banda attorno alla soglia (in percentuale della soglia)",
     "description": "Un post è da rivedere se il topic scelto più debole o l'escluso più forte ha probabilità entro "
                    "questa percentuale della propria soglia (15 = ±15%: con soglia 0,20 vuol dire ±0,03), se "
                    "locale e LLM divergono su un topic o se il post resta senza topic."},
    {"key": "review_tm_sim", "group": "Revisione", "type": "number", "default": 30, "min": 0, "max": 100,
     "label": "Topic modeling: similarità minima al topic (centesimi)",
     "description": "Oltre agli outlier (-1) sono da rivedere i post con similarità al centro del proprio topic sotto "
                    "questo valore (30 = 0,3)."},
    {"key": "review_tm_quota", "group": "Revisione", "type": "number", "default": 10, "min": 0, "max": 50,
     "label": "Topic modeling: quota meno rappresentativa di ogni gruppo (%)",
     "description": "Di ogni gruppo si segnalano sempre i post meno vicini al centro, in questa percentuale "
                    "(0 = nessuno). Serve soprattutto con NMF, che non lascia post fuori dai gruppi."},
    {"key": "review_rationale_timeout", "group": "Revisione", "type": "number", "default": 60, "min": 0, "max": 600,
     "label": "Motivazioni dell'LLM: tempo massimo (secondi)",
     "description": "A fine giro l'LLM spiega in breve i casi incerti di sentiment e topic; oltre questo tempo si chiude "
                    "senza le motivazioni restanti. 0 = nessuna motivazione."},
    {"key": "unclassified_mode", "group": "Metriche e riproducibilità", "type": "select", "default": "gold_positive",
     "options": [{"value": "gold_positive", "label": "Solo sui post che nel riferimento hanno almeno un topic"},
                 {"value": "literal", "label": "Su tutti i post"}],
     "label": "Unclassified Rate calcolato…",
     "description": "Definizione usata per scegliere le soglie del task 2. Da allineare a quella della Banca."},
    {"key": "seed", "group": "Metriche e riproducibilità", "type": "number", "default": 42, "min": 0, "max": 2**31 - 1,
     "label": "Seme casuale", "description": "Stesso seme e stessi file = stessi risultati (riproducibilità)."},
]
DEFAULTS = {f["key"]: f["default"] for f in SCHEMA}
_BY_KEY = {f["key"]: f for f in SCHEMA}


class SettingsError(ValueError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --- impostazioni ------------------------------------------------------------------------------

def _parse_sizes(v) -> tuple[int, ...]:
    vals = v if isinstance(v, (list, tuple)) else str(v).replace(";", ",").split(",")
    out = sorted({int(str(x).strip()) for x in vals if str(x).strip()})
    if not out or any(x < 2 or x > 200 for x in out):
        raise SettingsError("dimensioni dei cluster: interi tra 2 e 200, separati da virgola")
    return tuple(out)


def validate_values(values: dict) -> dict:
    """Valori ammessi (chiavi sconosciute rifiutate). Ritorna i valori normalizzati."""
    out: dict = {}
    for k, v in (values or {}).items():
        f = _BY_KEY.get(k)
        if f is None:
            raise SettingsError(f"impostazione sconosciuta: {k}")
        t = f["type"]
        if t == "number":
            try:
                n = int(v)
            except (TypeError, ValueError):
                raise SettingsError(f"{f['label']}: serve un numero intero") from None
            if not f["min"] <= n <= f["max"]:
                raise SettingsError(f"{f['label']}: tra {f['min']} e {f['max']}")
            out[k] = n
        elif t == "bool":
            out[k] = bool(v)
        elif t == "select":
            if v not in {o["value"] for o in f["options"]}:
                raise SettingsError(f"{f['label']}: valore non ammesso {v!r}")
            out[k] = v
        else:
            s = ("" if v is None else str(v)).strip()
            if k == "tm_sizes":
                s = ",".join(str(x) for x in _parse_sizes(s))
            if k == "azure_api_base" and s:
                if not s.startswith("https://"):
                    raise SettingsError("Endpoint Azure: deve iniziare con https://")
                # incollato dal portale con il percorso dell'operazione: LiteLLM lo aggiunge da sé
                # e l'endpoint v1 (…/openai/v1) si riconduce alla risorsa: è il percorso «deployments»
                # che LiteLLM usa per i modelli azure/<deployment> (provato su Foundry)
                s = re.sub(r"(/openai/v1)?(/responses|/chat/completions)?/?$", "", s.rstrip("/"))
            out[k] = s
    return out


def get_settings(db: Session, org_id: int) -> dict:
    row = db.get(RdiSettings, org_id)
    return {**DEFAULTS, **((row.values or {}) if row else {})}


def save_settings(db: Session, org_id: int, values: dict, user: str | None) -> dict:
    clean = validate_values(values)
    row = db.get(RdiSettings, org_id)
    if row is None:
        row = RdiSettings(org_id=org_id, values={})
        db.add(row)
    row.values = {**(row.values or {}), **clean}
    row.updated_by = user
    db.commit()
    return get_settings(db, org_id)


def run_config(values: dict):
    from app.reptech.core.rdi.runner import RunConfig
    v = {**DEFAULTS, **values}
    return RunConfig(embedding_model=v["embedding_model"] or None, sentiment_engine=v["sentiment_engine"],
                     topic_engine=v["topic_engine"], llm_model=v["llm_model"] or None,
                     unclassified_mode=v["unclassified_mode"], seed=int(v["seed"]),
                     tm_sizes=_parse_sizes(v["tm_sizes"]), llm_topic_names=bool(v["llm_topic_names"]),
                     train_columns=v.get("train_columns") or None, test_columns=v.get("test_columns") or None,
                     review_margin=float(v["review_margin"]) / 100, review_band=float(v["review_band"]) / 100,
                     review_tm_sim=float(v["review_tm_sim"]) / 100, review_tm_quota=float(v["review_tm_quota"]) / 100,
                     review_rationale_timeout=float(v["review_rationale_timeout"]))


def provider_of(model: str) -> str:
    return model.split("/", 1)[0] if model else ""


def llm_endpoint(values: dict) -> dict:
    """api_base/api_version espliciti solo per i provider Azure; altrimenti valgono quelli di LiteLLM."""
    if provider_of(values.get("llm_model") or "") not in ("azure", "azure_ai"):
        return {}
    base = values.get("azure_api_base") or None
    version = values.get("azure_api_version") or (AZURE_DEFAULT_API_VERSION if base else None)
    return {"api_base": base, "api_version": version}


def llm_params(values: dict) -> dict:
    """Parametri di chiamata oltre al modello: endpoint Azure e livello di ragionamento."""
    out = llm_endpoint(values)
    if values.get("llm_reasoning_effort"):
        out["reasoning_effort"] = values["llm_reasoning_effort"]
    return out


# --- anteprima ---------------------------------------------------------------------------------

def preview(train: bytes, train_name: str, test: bytes, test_name: str, taxonomy: bytes, taxonomy_name: str,
            train_columns: dict | None = None, test_columns: dict | None = None,
            golden: tuple[str, bytes] | None = None) -> dict:
    """Cosa verrà letto: tassonomia, colonne riconosciute, conteggi, anomalie, prime righe.
    Ogni parte riporta il proprio errore senza bloccare le altre (l'utente vede tutto in una volta)."""
    from app.reptech.core.rdi import dataset as D
    from app.reptech.core.rdi.taxonomy import load_taxonomy

    out: dict = {"ok": True, "taxonomy": None, "train": None, "test": None, "errors": []}
    tax = None
    try:
        tax = load_taxonomy(taxonomy)
        out["taxonomy"] = {"name": taxonomy_name, **tax.summary(),
                           "nodi": [{"nome": n.name, "padre": n.parent, "propagazione": bool(n.propagate)}
                                    for n in tax.nodes]}
    except Exception as exc:                                     # noqa: BLE001
        out["errors"].append(f"Tassonomia: {exc}")

    def _table(ds, kind):
        t = ds.table
        recs = ds.records
        info = {"name": train_name if kind == "train" else test_name, "formato": t.fmt,
                "separatore": t.delimiter, "codifica": t.encoding, "intestazione": t.header,
                "colonne": ds.columns, "righe": len(recs), "avvisi": ds.issues[:50], "avvisi_totali": len(ds.issues),
                "esempi": [{"id": r.id, "testo": r.text[:300], "sentiment": r.sentiment,
                            "topic": r.topics} for r in recs[:6]],
                # tutte le righe, per controllare i dati nella pagina (testo intero fino a 2000 caratteri)
                "righe_tutte": [{"id": r.id, "testo": r.text[:2000], "sentiment": r.sentiment, "topic": r.topics}
                                for r in recs]}
        if kind == "train":
            info["sentiment"] = dict(Counter(r.sentiment for r in recs if r.sentiment))
            topics = Counter(t for r in recs for t in (r.topics or []))
            info["topic_piu_frequenti"] = topics.most_common(10)
            info["senza_topic"] = sum(1 for r in recs if r.topics == [])
        return info

    if tax is not None:
        try:
            out["train"] = _table(D.load_training(D.read_table(train, train_name), tax, train_columns), "train")
        except Exception as exc:                                 # noqa: BLE001
            out["errors"].append(f"Training: {exc}")
    try:
        out["test"] = _table(D.load_test(D.read_table(test, test_name), test_columns), "test")
    except Exception as exc:                                     # noqa: BLE001
        out["errors"].append(f"Test: {exc}")
    out["golden"] = None
    if golden is not None and tax is not None:
        # etichette attese del test (solo prove interne): si affiancano alle righe del test per controllarle
        try:
            g = {r.id: r for r in D.load_golden(D.read_table(golden[1], golden[0]), tax).records}
            if out["test"]:
                for row in out["test"]["righe_tutte"]:
                    ref = g.get(row["id"])
                    row["sentiment_atteso"] = ref.sentiment if ref else None
                    row["topic_atteso"] = ref.topics if ref else None
                ids = {row["id"] for row in out["test"]["righe_tutte"]}
                out["golden"] = {"name": golden[0], "righe": len(g), "senza_test": len(set(g) - ids),
                                 "test_senza_golden": len(ids - set(g))}
            else:
                out["golden"] = {"name": golden[0], "righe": len(g), "senza_test": len(g), "test_senza_golden": 0}
        except Exception as exc:                                 # noqa: BLE001
            out["errors"].append(f"Golden: {exc}")
    if out["train"] and out["test"]:
        tr_ids = {r["id"] for r in out["train"]["esempi"]}
        if tr_ids & {r["id"] for r in out["test"]["esempi"]}:
            out["errors"].append("Training e test sembrano lo stesso file (stessi id nelle prime righe)")
    out["ok"] = not out["errors"]
    return out


# --- coda --------------------------------------------------------------------------------------

def create_run(db: Session, org_id: int, *, files: dict[str, tuple[str, bytes]], overrides: dict | None,
               label: str | None, user: str | None) -> RdiRun:
    """`files` = {"train": (nome, byte), "test": ..., "taxonomy": ..., "golden"?: ...}. La configurazione del giro è
    congelata adesso (impostazioni dell'org + modifiche del singolo giro): cambiare le impostazioni
    dopo non altera un giro già accodato."""
    extra = dict(overrides or {})
    cols = {k: extra.pop(k) for k in ("train_columns", "test_columns") if k in extra}
    real_data = bool(extra.pop("dati_reali", False))
    cfg = {**get_settings(db, org_id), **validate_values(extra), **{k: v for k, v in cols.items() if v}}
    if real_data:                                    # materiale della Banca: solo deployment in zona UE
        from app.reptech.ai_config import check_real_data
        check_real_data(db, org_id, cfg)
        cfg["dati_reali"] = True
    if cfg["sentiment_engine"] == "llm" or cfg["topic_engine"] == "llm":
        if not cfg["llm_model"]:
            raise SettingsError("Motore «solo LLM» scelto ma nessun modello LLM impostato")
    run_config(cfg)                                              # verifica che sia costruibile
    prof = db.query(AiConfig.active_profile).filter(AiConfig.org_id == org_id).scalar()
    if prof:
        cfg["profilo"] = prof                                    # solo descrittivo (intestazione del giro)
    run = RdiRun(org_id=org_id, label=(label or "").strip() or None, status="queued", config=cfg,
                 train_name=files["train"][0], train_data=files["train"][1],
                 test_name=files["test"][0], test_data=files["test"][1],
                 taxonomy_name=files["taxonomy"][0], taxonomy_data=files["taxonomy"][1],
                 golden_name=files["golden"][0] if files.get("golden") else None,
                 golden_data=files["golden"][1] if files.get("golden") else None,
                 progress={"stage": "in coda", "frac": 0.0, "log": []}, requested_by=user)
    db.add(run)
    db.commit()
    return run


# «Prova generale» (mercoledì 16): i tre formati dei kit finti, più a scelta Foundry configurato ma spento.
REHEARSAL = [("A", 7, "kit A (CSV ;)"), ("B", 8, "kit B (Excel)"), ("C", 9, "kit C (CSV , + JSON)")]
FOUNDRY_DOWN = {"llm_model": "azure/prova-spento", "azure_api_base": "https://foundry-spento.invalid",
                "sentiment_engine": "auto", "topic_engine": "auto"}


def create_rehearsal(db: Session, org_id: int, *, foundry_down: bool, user: str | None) -> list[RdiRun]:
    """Accoda i kit A/B/C con il loro golden (configurazione corrente dell'organizzazione) e, se chiesto,
    un giro con un endpoint LLM inesistente: deve chiudersi con i motori locali, dichiarandolo."""
    from app.reptech.core.rdi.kit import kit_files
    cases = [(v, seed, name, None) for v, seed, name in REHEARSAL]
    if foundry_down:
        cases.append(("A", 10, "Foundry spento (kit A)", FOUNDRY_DOWN))
    return [create_run(db, org_id, files=kit_files(v, seed=seed), overrides=ov,
                       label=f"Prova generale · {name}", user=user) for v, seed, name, ov in cases]


def worker_id() -> str:
    """Identità del processo worker: in Azure ogni replica (e ogni revisione) ha il suo hostname."""
    return f"{socket.gethostname()}:{os.getpid()}"


def claim_next(db: Session, worker: str | None = None) -> RdiRun | None:
    run = (db.query(RdiRun).filter(RdiRun.status == "queued").order_by(RdiRun.id)
           .with_for_update(skip_locked=True).first())
    if run is None:
        db.rollback()
        return None
    prev = run.progress or {}
    run.status, run.started_at = "running", _now()
    run.progress = {"stage": "avvio del giro", "frac": 0.0, "log": list(prev.get("log") or [])[-20:],
                    "worker": worker or worker_id(), "battito": _now().isoformat(),
                    "riprese": int(prev.get("riprese") or 0)}
    db.commit()
    return run


def _last_beat(run: RdiRun) -> datetime | None:
    raw = (run.progress or {}).get("battito")
    when = None
    if raw:
        try:
            when = datetime.fromisoformat(raw)
        except (TypeError, ValueError):
            when = None
    when = when or run.started_at
    if when is not None and when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when


def requeue_orphans(db: Session, *, stale_seconds: float | None = None) -> int:
    """Giri `running`/`cancel_requested` senza battito da più di `stale_seconds` (il worker che li eseguiva
    si è fermato: riavvio, nuova revisione, memoria esaurita): i primi tornano in coda, i secondi si
    chiudono come annullati. Dopo `MAX_RESUMES` riprese il giro si chiude come fallito, perché un giro che
    ferma sempre il worker non deve ripetersi all'infinito. Va chiamata solo da un worker libero.
    Ritorna quanti giri sono tornati in coda."""
    limit = ORPHAN_SECONDS if stale_seconds is None else stale_seconds
    now = _now()
    n = 0
    for run in db.query(RdiRun).filter(RdiRun.status.in_(("running", "cancel_requested"))).all():
        beat_at = _last_beat(run)
        if beat_at is not None and (now - beat_at).total_seconds() <= limit:
            continue
        p = dict(run.progress or {})
        log = list(p.get("log") or [])
        quiet = f"nessun segnale dal worker da oltre {int(limit // 60) or 1} minuti"
        if run.status == "cancel_requested":
            run.status, run.finished_at = "cancelled", now
            p.update(stage="annullato", frac=1.0, log=log + [f"annullamento chiuso: {quiet}"])
        elif int(p.get("riprese") or 0) >= MAX_RESUMES:
            run.status, run.finished_at = "failed", now
            run.error = (f"Il worker si è interrotto {MAX_RESUMES + 1} volte durante questo giro ({quiet}): "
                         "giro chiuso. Si può riprovare.")
            p.update(stage="fallito", frac=1.0, log=log + [run.error])
        else:
            run.status, run.started_at = "queued", None
            p.update(stage="in coda", frac=0.0, riprese=int(p.get("riprese") or 0) + 1,
                     log=log + [f"rimesso in coda in automatico: {quiet} (ripresa {int(p.get('riprese') or 0) + 1}"
                                f" di {MAX_RESUMES})"])
            n += 1
        p.pop("worker", None)
        run.progress = p
        logger.warning("rdi: giro %s senza battito (%s) → %s", run.id, beat_at, run.status)
    db.commit()
    return n


def requeue_stale(db: Session) -> int:
    """All'avvio del worker: i giri rimasti a metà tornano in coda, quelli da annullare si chiudono. Stesso
    criterio del controllo periodico: un giro con battito recente è di un'altra replica ancora viva (durante
    il cambio di revisione la vecchia lavora ancora per qualche istante) e non va eseguito due volte."""
    return requeue_orphans(db)


def cancel(db: Session, run: RdiRun) -> RdiRun:
    if run.status == "queued":
        run.status, run.finished_at = "cancelled", _now()
    elif run.status == "running":
        run.status = "cancel_requested"
    db.commit()
    return run


RETRYABLE = ("failed", "cancelled")


def retry_run(db: Session, run: RdiRun, user: str | None) -> RdiRun:
    """Nuovo giro con gli stessi file e la stessa configurazione congelata; il giro di partenza resta."""
    if run.status not in RETRYABLE:
        raise SettingsError("Si può riprovare solo un giro fallito o annullato")
    cfg = dict(run.config or {})
    if cfg.get("dati_reali"):                        # i deployment possono essere cambiati dal primo giro
        from app.reptech.ai_config import check_real_data
        check_real_data(db, run.org_id, cfg)
    prof = db.query(AiConfig.active_profile).filter(AiConfig.org_id == run.org_id).scalar()
    cfg.pop("profilo", None)
    if prof:
        cfg["profilo"] = prof
    new = RdiRun(org_id=run.org_id, label=f"{run.label or f'Giro {run.id}'} (riprova)", status="queued",
                 config=cfg, train_name=run.train_name, train_data=run.train_data,
                 test_name=run.test_name, test_data=run.test_data, taxonomy_name=run.taxonomy_name,
                 taxonomy_data=run.taxonomy_data, golden_name=run.golden_name, golden_data=run.golden_data,
                 progress={"stage": "in coda", "frac": 0.0, "log": []}, requested_by=user)
    db.add(new)
    db.commit()
    return new


def _summary(rep) -> dict:
    t = rep.tasks
    return {"ok": rep.ok, "secondi": rep.seconds,
            "sentiment": {k: t.get("sentiment", {}).get(k) for k in ("motore", "punti_cv", "stima_prudente", "dettaglio", "errore")},
            "topic_analysis": {k: t.get("topic_analysis", {}).get(k)
                               for k in ("motore", "punti_cv", "stima_prudente", "dettaglio", "test_senza_topic",
                                         "topic_medi_test", "errore")},
            "topic_modeling": {k: t.get("topic_modeling", {}).get(k)
                               for k in ("metodo", "numero_topic", "outlier", "qualita", "punti_stimati", "stabilita",
                                         "errore")},
            "validazione": [{"file": v["file"], "ok": v["ok"], "errori": v["errori"][:5]} for v in rep.validation],
            "dati": {"train": rep.data.get("train", {}).get("righe"), "test": rep.data.get("test", {}).get("righe")},
            "tassonomia": {k: rep.taxonomy.get(k) for k in ("topic", "macro_topic", "con_propagazione")}}


def _score_golden(out: Path, golden: tuple[str, bytes], taxonomy: bytes) -> dict:
    """Un golden sbagliato non deve far fallire un giro riuscito: l'errore resta nel riepilogo."""
    from app.reptech.core.rdi.score import score_outputs
    from app.reptech.core.rdi.taxonomy import load_taxonomy
    try:
        return score_outputs(out, golden[1], golden[0], load_taxonomy(taxonomy))
    except Exception as exc:                                     # noqa: BLE001
        return {"errore": f"golden non utilizzabile: {type(exc).__name__}: {str(exc)[:200]}"}


def zip_dir(folder: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.iterdir()):
            if p.is_file():
                z.write(p, p.name)
    return buf.getvalue()


def build_embedder(db: Session, org_id: int, values: dict):
    """Embedding via API (Foundry) con la chiave dell'organizzazione; None = modello locale (lo carica il runner)."""
    from app.reptech.core.rdi.local import api_embedder, is_api_embedding
    from app.security.keys import resolve_api_key
    model = values.get("embedding_model")
    if not is_api_embedding(model):
        return None
    base = values.get("azure_api_base") or None
    prov = provider_of(model)
    # stessa risorsa Foundry: la chiave «azure» vale anche per i modelli azure_ai (Cohere…)
    key = resolve_api_key(prov, db, org_id) or (resolve_api_key("azure", db, org_id) if prov == "azure_ai" else None)
    version = (values.get("azure_api_version") or AZURE_DEFAULT_API_VERSION) if base and prov == "azure" else None
    return api_embedder(model, api_key=key, api_base=base, api_version=version)


def build_llm(db: Session, org_id: int, values: dict):
    """Motore LLM con chiave risolta una volta sola (i thread del motore non toccano il DB)."""
    from app.reptech.core.rdi.llm import LLMEngine, litellm_complete
    from app.security.keys import resolve_api_key
    model = values.get("llm_model")
    if not model:
        return None
    key = resolve_api_key(provider_of(model), db, org_id)
    fn = litellm_complete(model, timeout=float(values["llm_timeout"]), api_key=key, **llm_params(values))
    effort = values.get("llm_reasoning_effort") or None       # con un livello la temperatura non si invia
    return LLMEngine(model, fn, batch_size=int(values["llm_batch_size"]), concurrency=int(values["llm_concurrency"]),
                     temperature=None if effort else 0.0, reasoning_effort=effort)


def _llm_stats(llm) -> dict | None:
    """Chiamate, errori e tempo medio dell'LLM fin qui (per l'avanzamento dal vivo)."""
    if not llm or not hasattr(llm, "calls"):
        return None
    calls = int(getattr(llm, "calls", 0) or 0)
    secs = float(getattr(llm, "seconds", 0.0) or 0.0)
    return {"chiamate": calls, "errori": int(getattr(llm, "errors", 0) or 0),
            "secondi_medi": round(secs / calls, 2) if calls else None}


def process(session_factory, run_id: int, *, runner=None, embedder=None, llm=None, worker: str | None = None) -> str:
    """Esegue un giro già reclamato. L'avanzamento si scrive con sessioni brevi (al più ogni 2 s) così
    l'interfaccia lo vede mentre il giro va avanti; lì si legge anche la richiesta di annullamento."""
    from app.reptech.core.rdi import runner as R
    runner = runner or R.run
    with session_factory() as db:
        run = db.get(RdiRun, run_id)
        cfg_values = dict(run.config or {})
        inputs = R.Inputs(run.train_data, run.train_name, run.test_data, run.test_name,
                          run.taxonomy_data, run.taxonomy_name)
        golden = (run.golden_name, run.golden_data) if run.golden_data else None
        org_id = run.org_id
        llm_note = None
        if embedder is None:
            try:
                embedder = build_embedder(db, org_id, cfg_values)
            except Exception as exc:                             # noqa: BLE001 — il runner ripiega sul TF-IDF
                logger.warning("rdi: embedding via API non costruibile (%s)", exc)
        if llm is None:
            try:
                llm = build_llm(db, org_id, cfg_values)
            except Exception as exc:                             # noqa: BLE001 — si prosegue senza LLM
                logger.warning("rdi: LLM non costruibile (%s): solo motori locali", exc)
                llm_note = (f"LLM {cfg_values.get('llm_model')} non utilizzabile ({type(exc).__name__}: "
                            f"{str(exc)[:200]}): solo motori locali")
    log: list[str] = [llm_note] if llm_note else []
    last = [0.0]
    live: dict = {}
    state: dict = {"stage": None, "frac": 0.0, "llm": None}
    lock = threading.Lock()              # scritture dell'avanzamento: thread del giro e timer dei contatori LLM
    stop = threading.Event()
    me = worker or worker_id()
    owned = [True]                       # False se il giro è stato ripreso da un altro worker
    written = [time.monotonic()]
    with session_factory() as s:
        r0 = s.get(RdiRun, run_id)
        base = {k: v for k, v in (r0.progress or {}).items() if k in ("riprese",)}
        earlier = list((r0.progress or {}).get("log") or [])
    log[:0] = earlier                    # le righe delle riprese precedenti restano nel registro

    def _write(from_timer: bool = False) -> bool:
        """Scrive l'avanzamento dallo stato in memoria (con il battito); True se il giro va interrotto:
        annullamento richiesto, oppure giro ripreso da un altro worker (allora non si scrive nulla)."""
        with lock:
            if from_timer and stop.is_set():
                return False
            state["llm"] = _llm_stats(llm)
            with session_factory() as s:
                r = s.get(RdiRun, run_id)
                owner = (r.progress or {}).get("worker")
                if r.status not in ("running", "cancel_requested") or owner not in (None, me):
                    owned[0] = False
                    return True
                r.progress = {"stage": state["stage"], "frac": round(state["frac"], 3), "log": log[-200:],
                              "incerti": dict(live.get("incerti", {})), "llm": state["llm"],
                              "worker": me, "battito": _now().isoformat(), **base}
                cancelled = r.status == "cancel_requested"
                beat(s, "ml")                                    # anche durante un giro lungo
            written[0] = time.monotonic()
            return cancelled

    def progress(msg: str, frac: float) -> None:
        log.append(msg)
        state["stage"], state["frac"] = msg, frac
        now = time.monotonic()
        if now - last[0] < 2.0 and frac < 1.0:
            return
        last[0] = now
        if _write():
            raise R.RunCancelled()

    def _tick() -> None:
        """Le chiamate all'LLM e i passi lunghi (topic modeling) durano minuti senza passi del runner: qui si
        aggiornano i contatori LLM e, almeno ogni `RUN_BEAT_SECONDS`, il battito del giro."""
        while not stop.wait(LIVE_LLM_SECONDS):
            if state["stage"] is None:
                continue
            due = time.monotonic() - written[0] >= RUN_BEAT_SECONDS
            if not due and _llm_stats(llm) == state["llm"]:
                continue
            try:
                _write(from_timer=True)          # l'annullamento lo vede il prossimo passo del runner
            except Exception:                                    # noqa: BLE001 — si riprova al giro dopo
                logger.debug("rdi: battito/contatori del giro non scritti", exc_info=True)

    ticker = threading.Thread(target=_tick, name=f"rdi-live-{run_id}", daemon=True)
    ticker.start()

    status, summary, blob, error, review, predictions = "failed", None, None, None, None, None
    try:
        with tempfile.TemporaryDirectory(prefix="rdi_") as tmp:
            rep = runner(inputs, tmp, run_config(cfg_values), progress=progress, embedder=embedder, llm=llm,
                         live=live)
            blob = zip_dir(Path(tmp))
            summary = _summary(rep)
            review, predictions = getattr(rep, "review", None), getattr(rep, "predictions", None)
            if review:
                summary["revisione"] = {t: len(v.get("cases", [])) for t, v in review.get("tasks", {}).items()}
            if golden:
                summary["golden"] = _score_golden(Path(tmp), golden, inputs.taxonomy)
                log.append("punteggio sul golden: " + (
                    f"sentiment {summary['golden']['sentiment_punti']}/10, topic {summary['golden']['topic_punti']}/10"
                    if "errore" not in summary["golden"] else summary["golden"]["errore"]))
            status = "done"
            error = None if rep.ok else "Giro completato con avvisi: vedere la validazione e il report"
    except R.RunCancelled:
        status, error = ("cancelled", "Annullato dall'utente") if owned[0] else ("superseded", None)
    except Exception as exc:                                     # noqa: BLE001
        logger.exception("rdi: giro %s fallito", run_id)
        error = str(exc)[:1000]
    finally:
        stop.set()
        ticker.join(timeout=10)
    if not owned[0]:
        logger.warning("rdi: giro %s ripreso da un altro worker: questo esito non viene salvato", run_id)
        return "superseded"

    def _save(review, predictions) -> None:
        with session_factory() as s:
            r = s.get(RdiRun, run_id)
            r.status, r.summary, r.result_zip, r.error, r.finished_at = status, summary, blob, error, _now()
            r.review, r.predictions = review, predictions
            r.progress = {"stage": {"done": "completato", "cancelled": "annullato"}.get(status, "fallito"),
                          "frac": 1.0, "log": log[-200:], "incerti": dict(live.get("incerti", {})),
                          "llm": _llm_stats(llm), **base}
            s.commit()
    attempts = [(review, predictions)]
    if review is not None and predictions is not None:
        attempts.append((None, predictions))
    if review is not None or predictions is not None:
        attempts.append((None, None))
    with lock:                           # il timer è fermo; il lucchetto evita comunque sovrapposizioni
        for k, (rv, pr) in enumerate(attempts):
            try:
                if k and rv is None and summary:
                    summary.pop("revisione", None)
                _save(rv, pr)
                break
            except Exception as exc:                             # noqa: BLE001 — la consegna prima della revisione
                if k == len(attempts) - 1:
                    raise
                logger.exception("rdi: giro %s, salvataggio con revisione non riuscito", run_id)
                what = ("casi incerti" if attempts[k + 1][1] is not None else
                        "output del modello" if rv is None else "casi incerti e output del modello")
                log.append(f"{what} non salvati ({type(exc).__name__}: {str(exc)[:200]}): giro senza revisione")
    return status


# --- diagnostica -------------------------------------------------------------------------------

def hf_repo_id(model: str) -> str:
    """I nomi brevi (es. MiniLM) sono della collezione sentence-transformers; gli altri sono già completi."""
    return model if "/" in model else f"sentence-transformers/{model}"


def worker_info() -> dict:
    """Cosa sa fare il worker (versioni, modello di embedding già in cache)."""
    from app.reptech.core.rdi.runner import _env
    info = {"env": _env(), "pid": os.getpid(), "embedding_in_cache": {}}
    try:
        from huggingface_hub import try_to_load_from_cache

        from app.reptech.core.rdi.local import is_api_embedding
        for e in EMBEDDINGS:
            v = e["value"]
            if v and not is_api_embedding(v):            # i modelli via API non hanno cache locale
                hit = try_to_load_from_cache(hf_repo_id(v), "config.json")
                info["embedding_in_cache"][v] = isinstance(hit, str)
    except Exception:                                            # noqa: BLE001
        pass
    return info


def beat(db: Session, name: str, info: dict | None = None) -> None:
    row = db.get(WorkerHeartbeat, name)
    if row is None:
        row = WorkerHeartbeat(name=name, seen_at=_now(), info=info)
        db.add(row)
    else:
        row.seen_at = _now()
        if info is not None:
            row.info = info
    db.commit()


def worker_status(db: Session, name: str = "ml") -> dict:
    row = db.get(WorkerHeartbeat, name)
    if row is None:
        return {"online": False, "seen_at": None, "info": None}
    seen = row.seen_at if row.seen_at.tzinfo else row.seen_at.replace(tzinfo=timezone.utc)
    age = (_now() - seen).total_seconds()
    return {"online": age < STALE_HEARTBEAT_SECONDS, "seen_at": seen.isoformat(), "age_seconds": int(age),
            "info": row.info}
