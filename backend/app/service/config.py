"""Configurazione parametrica dei requisiti di servizio, una per organizzazione.

I valori veri (numeri dell'Help Desk, referenti della Banca, tracciato dei file di anagrafica e ruoli)
arrivano nella fase di impianto: qui ci sono i default e la validazione, il resto si imposta da
«Amministrazione» senza toccare il codice.
"""
from __future__ import annotations

import copy
import re
from typing import Any

from sqlalchemy.orm import Session

from app.models import ServiceConfig

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
FORMATS = ("csv", "json", "xml")

DEFAULTS: dict[str, Any] = {
    "helpdesk": {
        "tollfree": "",            # numero verde nazionale
        "international": "",       # numero tradizionale per l'estero
        "email": "",               # casella a cui inoltrare le richieste del form
        "hours": "Giorni feriali, 07:30–18:45",
        "languages": "Italiano, English",
    },
    "maintenance": {"contacts": []},   # referenti della Banca per gli avvisi via e-mail
    "directory": {
        "users": {"format": "csv", "delimiter": ";", "encoding": "utf-8", "email_field": "email",
                  "name_fields": ["nome", "cognome"], "records": "utenti", "record": "utente"},
        "roles": {"format": "csv", "delimiter": ";", "encoding": "utf-8", "email_field": "email",
                  "role_field": "ruolo", "records": "ruoli", "record": "ruolo",
                  "user_codes": ["REPTECH_USER"], "supervisor_codes": ["REPTECH_SUPERVISOR"]},
        "max_removal_pct": 50,     # un file che toglierebbe più di questa quota di utenti viene respinto
    },
}


class ConfigError(ValueError):
    pass


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _merge(out[k], v)
        elif k in out:
            out[k] = v
    return out


def load(db: Session, org_id: int) -> dict:
    row = db.query(ServiceConfig).filter(ServiceConfig.org_id == org_id).first()
    return _merge(DEFAULTS, row.data if row else {})


def _str(v, field: str, limit: int = 200) -> str:
    if not isinstance(v, str) or len(v) > limit:
        raise ConfigError(f"«{field}»: testo non valido (massimo {limit} caratteri).")
    return v.strip()


def _names(v, field: str) -> list[str]:
    if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
        raise ConfigError(f"«{field}»: serve un elenco di nomi.")
    return [x.strip() for x in v]


def validate(data: dict) -> dict:
    """Unisce ai default e controlla i valori; solleva ConfigError con un messaggio in italiano."""
    cfg = _merge(DEFAULTS, data or {})
    hd = cfg["helpdesk"]
    for k in ("tollfree", "international", "hours", "languages"):
        hd[k] = _str(hd[k], f"Help Desk · {k}")
    hd["email"] = _str(hd["email"], "Help Desk · e-mail", 320)
    if hd["email"] and not EMAIL_RE.match(hd["email"]):
        raise ConfigError("Help Desk: l'indirizzo e-mail non è valido.")
    contacts = cfg["maintenance"]["contacts"]
    if not isinstance(contacts, list):
        raise ConfigError("Referenti: serve un elenco di indirizzi e-mail.")
    clean = []
    for c in contacts:
        c = str(c).strip().lower()
        if not EMAIL_RE.match(c):
            raise ConfigError(f"Referenti: «{c}» non è un indirizzo e-mail valido.")
        if c not in clean:
            clean.append(c)
    cfg["maintenance"]["contacts"] = clean
    d = cfg["directory"]
    for kind in ("users", "roles"):
        f = d[kind]
        if f["format"] not in FORMATS:
            raise ConfigError(f"Formato del file non previsto: «{f['format']}» (ammessi: CSV, JSON, XML).")
        for k in ("delimiter", "encoding", "email_field", "records", "record"):
            f[k] = _str(f[k], f"{kind} · {k}", 64)
        if f["format"] == "csv" and len(f["delimiter"]) != 1:
            raise ConfigError("Il separatore del CSV deve essere un solo carattere.")
        if not f["email_field"]:
            raise ConfigError("Va indicato il campo che contiene l'e-mail.")
    d["users"]["name_fields"] = _names(d["users"]["name_fields"], "campi del nome")
    r = d["roles"]
    r["role_field"] = _str(r["role_field"], "campo del ruolo", 64)
    r["user_codes"], r["supervisor_codes"] = _names(r["user_codes"], "codici RepTech User"), \
        _names(r["supervisor_codes"], "codici RepTech Supervisor")
    if set(c.upper() for c in r["user_codes"]) & set(c.upper() for c in r["supervisor_codes"]):
        raise ConfigError("Lo stesso codice non può valere sia per RepTech User sia per RepTech Supervisor.")
    try:
        pct = int(d["max_removal_pct"])
    except (TypeError, ValueError) as exc:
        raise ConfigError("La soglia di rimozione deve essere un numero tra 1 e 100.") from exc
    if not 1 <= pct <= 100:
        raise ConfigError("La soglia di rimozione deve essere un numero tra 1 e 100.")
    d["max_removal_pct"] = pct
    return cfg


def save(db: Session, org_id: int, data: dict, who: str | None) -> dict:
    cfg = validate(data)
    row = db.query(ServiceConfig).filter(ServiceConfig.org_id == org_id).first()
    if row is None:
        row = ServiceConfig(org_id=org_id, data=cfg)
        db.add(row)
    mail = (row.data or {}).get("mail")      # posta in uscita: sezione a parte (app.email.org_config), da non perdere
    row.data, row.updated_by = ({**cfg, "mail": mail} if mail is not None else cfg), who
    db.commit()
    return cfg
