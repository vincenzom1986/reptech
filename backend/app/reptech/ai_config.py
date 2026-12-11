"""Impostazioni › Intelligenza artificiale: deployment dichiarati, profili, conformità dei giri.

- Deployment: l'amministratore dichiara i deployment della risorsa Foundry (nome, tipo, residenza dei
  dati). Il nome è quello usato nei modelli `azure/<nome>`. La residenza non si ricava dalla sola chiave:
  la dichiara chi ha creato il deployment (Data Zone UE oppure Global).
- Profili: configurazioni complete con nome; «attivare» un profilo scrive le sue impostazioni come
  impostazioni correnti dell'organizzazione (i giri già accodati restano congelati).
- Conformità: un giro con DATI REALI non può usare un deployment Global o non dichiarato.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import AiConfig
from app.reptech import rdi_jobs as J

KINDS = ("llm", "embedding")
RESIDENCY = ("eu", "global")
RESIDENCY_LABEL = {"eu": "Data Zone UE", "global": "Global"}
MAX_PROFILES = 20


class AiConfigError(ValueError):
    pass


def _row(db: Session, org_id: int) -> AiConfig:
    row = db.get(AiConfig, org_id)
    if row is None:
        row = AiConfig(org_id=org_id, deployments=[], profiles=[])
        db.add(row)
        db.flush()
    return row


def default_profiles(current: dict) -> list[dict]:
    """Profili iniziali: si parte dal modello LLM già configurato (i nomi dei deployment sono del tenant)."""
    llm = current.get("llm_model") or ""
    base = {k: current[k] for k in J.DEFAULTS if k in current}
    now = datetime.now(timezone.utc).isoformat()
    out = [
        {"name": "Prova 17/12 – consigliato",
         "description": "LLM in gara con i motori locali, embedding più accurato via Foundry (ripiego locale "
                        "automatico), ragionamento spento per la velocità.",
         "values": {**base, "llm_model": llm, "llm_reasoning_effort": current.get("llm_reasoning_effort") or "",
                    "embedding_model": "azure/text-embedding-3-large", "sentiment_engine": "auto",
                    "topic_engine": "auto", "llm_topic_names": bool(llm), "llm_concurrency": 16}},
        {"name": "Foundry spento",
         "description": "Piano B: solo modelli locali inclusi nell'immagine del worker, nessuna chiamata esterna.",
         "values": {**base, "llm_model": "", "llm_reasoning_effort": "",
                    "embedding_model": "intfloat/multilingual-e5-large", "sentiment_engine": "local",
                    "topic_engine": "local", "llm_topic_names": False}},
        {"name": "Massima accuratezza",
         "description": "Come il consigliato, con ragionamento basso e più dimensioni per il topic modeling: "
                        "più lento.",
         "values": {**base, "llm_model": llm, "llm_reasoning_effort": "low" if llm else "",
                    "embedding_model": "azure/text-embedding-3-large", "sentiment_engine": "auto",
                    "topic_engine": "auto", "llm_topic_names": bool(llm), "tm_sizes": "5,8,10,15"}},
    ]
    for p in out:
        p["values"] = J.validate_values(p["values"])
        p["updated_by"], p["updated_at"] = "sistema", now
    return out


def get_config(db: Session, org_id: int) -> dict:
    row = _row(db, org_id)
    current = J.get_settings(db, org_id)
    if not row.profiles:
        row.profiles = default_profiles(current)
        db.commit()
    active = next((p for p in row.profiles if p["name"] == row.active_profile), None)
    modified = bool(active) and any(current.get(k) != v for k, v in active["values"].items())
    return {"deployments": row.deployments or [], "profiles": row.profiles, "active_profile": row.active_profile,
            "active_modified": modified, "current": current,
            "residency_problems": residency_problems(row.deployments or [], current)}


def _clean_deployments(items: list[dict]) -> list[dict]:
    out, seen = [], set()
    for it in items or []:
        name = str(it.get("name") or "").strip()
        if not name:
            raise AiConfigError("Deployment: il nome è obbligatorio")
        if name.lower() in seen:
            raise AiConfigError(f"Deployment «{name}» ripetuto")
        seen.add(name.lower())
        kind, res = it.get("kind"), it.get("residency")
        if kind not in KINDS:
            raise AiConfigError(f"Deployment «{name}»: tipo non valido (llm o embedding)")
        if res not in RESIDENCY:
            raise AiConfigError(f"Deployment «{name}»: residenza dei dati non valida (eu o global)")
        out.append({"name": name, "kind": kind, "residency": res})
    return out


def save_deployments(db: Session, org_id: int, items: list[dict], user: str | None) -> list[dict]:
    row = _row(db, org_id)
    row.deployments = _clean_deployments(items)
    row.updated_by = user
    db.commit()
    return row.deployments


def deployment_of(model: str | None) -> str | None:
    """`azure/gpt-6-sol` → `gpt-6-sol`; None per i modelli locali o vuoti."""
    from app.reptech.core.rdi.local import is_api_embedding
    if not model or not is_api_embedding(model):
        return None
    return model.split("/", 1)[1]


def residency_problems(deployments: list[dict], values: dict) -> list[str]:
    """Deployment usati da una configurazione che NON possono ricevere dati reali."""
    by_name = {d["name"].lower(): d for d in deployments}
    out = []
    for key, role in (("llm_model", "Modello LLM"), ("embedding_model", "Embedding")):
        dep = deployment_of(values.get(key))
        if dep is None:
            continue
        d = by_name.get(dep.lower())
        if d is None:
            out.append(f"{role} «{dep}»: residenza dei dati non dichiarata (Impostazioni › Intelligenza "
                       "artificiale › Connessioni)")
        elif d["residency"] != "eu":
            out.append(f"{role} «{dep}»: deployment {RESIDENCY_LABEL[d['residency']]}, i dati possono essere "
                       "elaborati fuori dall'UE")
    return out


def check_real_data(db: Session, org_id: int, values: dict) -> None:
    row = db.get(AiConfig, org_id)
    problems = residency_problems((row.deployments if row else None) or [], values)
    if problems:
        raise J.SettingsError("Giro con dati reali bloccato: " + "; ".join(problems))


def save_profile(db: Session, org_id: int, name: str, values: dict, description: str | None,
                 user: str | None, *, original_name: str | None = None) -> dict:
    name = (name or "").strip()
    if not name or len(name) > 80:
        raise AiConfigError("Nome del profilo: obbligatorio, al massimo 80 caratteri")
    clean = J.validate_values(values or {})
    row = _row(db, org_id)
    profiles = list(row.profiles or [])
    key = (original_name or name).strip().lower()
    if name.lower() != key and any(p["name"].lower() == name.lower() for p in profiles):
        raise AiConfigError(f"Esiste già un profilo «{name}»")
    prof = {"name": name, "description": (description or "").strip()[:300], "values": clean,
            "updated_by": user, "updated_at": datetime.now(timezone.utc).isoformat()}
    idx = next((i for i, p in enumerate(profiles) if p["name"].lower() == key), None)
    if idx is None:
        if len(profiles) >= MAX_PROFILES:
            raise AiConfigError(f"Al massimo {MAX_PROFILES} profili")
        profiles.append(prof)
    else:
        if row.active_profile and row.active_profile.lower() == key:
            row.active_profile = name
        profiles[idx] = prof
    row.profiles = profiles
    row.updated_by = user
    db.commit()
    return prof


def delete_profile(db: Session, org_id: int, name: str, user: str | None) -> None:
    row = _row(db, org_id)
    if row.active_profile and row.active_profile.lower() == name.lower():
        raise AiConfigError("Il profilo attivo non si può eliminare: attivane prima un altro")
    left = [p for p in row.profiles or [] if p["name"].lower() != name.lower()]
    if len(left) == len(row.profiles or []):
        raise LookupError(name)
    row.profiles = left
    row.updated_by = user
    db.commit()


def activate_profile(db: Session, org_id: int, name: str, user: str | None) -> dict:
    row = _row(db, org_id)
    prof = next((p for p in row.profiles or [] if p["name"].lower() == name.lower()), None)
    if prof is None:
        raise LookupError(name)
    # il profilo SOSTITUISCE le impostazioni (i valori non indicati tornano ai predefiniti)
    values = J.save_settings(db, org_id, {**J.DEFAULTS, **prof["values"]}, user)
    row.active_profile = prof["name"]
    row.updated_by = user
    db.commit()
    return values
