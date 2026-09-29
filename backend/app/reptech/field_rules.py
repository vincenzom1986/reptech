"""Controlli automatici sui campi compilati dagli utenti (RNF-ACC-OBB-005).

Il Supervisor definisce, per progetto, il valore corretto dei campi (obbligatorio, minimo, massimo —
per i testi è la lunghezza —, formato con espressione regolare, valori ammessi) e il messaggio di
avviso. Le regole valgono sia nel browser (blocco prima dell'invio, messaggio accanto al campo) sia
sul server (422 con lo stesso messaggio: nessuna richiesta aggira il controllo).
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

# campo → etichetta, tipo (text | int | number) e regola predefinita
FIELDS: dict[str, dict[str, Any]] = {
    "contenuti.ricerca": {"label": "Ricerca nei contenuti", "kind": "text", "default": {"min": 2, "max": 100}},
    "filtri.score_min": {"label": "Score minimo (filtri)", "kind": "number", "default": {"min": -1, "max": 1}},
    "filtri.score_max": {"label": "Score massimo (filtri)", "kind": "number", "default": {"min": -1, "max": 1}},
    "report.anno": {"label": "Anno del report", "kind": "int", "default": {"min": 2000, "max": 2100}},
    "playground.testo": {"label": "Testo da analizzare (playground)", "kind": "text",
                         "default": {"required": True, "min": 3, "max": 5000}},
    "fonti.url": {"label": "Indirizzo della fonte automatica", "kind": "text",
                  "default": {"pattern": r"https?://\S+", "max": 500}},
    "fonti.intervallo_minuti": {"label": "Intervallo della fonte automatica (minuti)", "kind": "int",
                                "default": {"min": 15, "max": 10080}},
    "dizionari.nota": {"label": "Nota del caricamento dizionario", "kind": "text", "default": {"max": 500}},
}
RULE_KEYS = ("required", "min", "max", "pattern", "allowed", "message")
MAX_PATTERN = 200


class RuleError(ValueError):
    pass


def validate_rule(field: str, rule: dict) -> dict:
    """Normalizza una regola inviata dal Supervisor; RuleError con il motivo se non è valida."""
    if field not in FIELDS:
        raise RuleError(f"Campo sconosciuto: {field}")
    if not isinstance(rule, dict):
        raise RuleError("La regola deve essere un oggetto")
    bad = set(rule) - set(RULE_KEYS)
    if bad:
        raise RuleError(f"Chiavi non ammesse: {', '.join(sorted(bad))}")
    out: dict[str, Any] = {}
    if rule.get("required") is not None:
        if not isinstance(rule["required"], bool):
            raise RuleError("'required' deve essere vero o falso")
        out["required"] = rule["required"]
    for k in ("min", "max"):
        v = rule.get(k)
        if v in (None, ""):
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise RuleError(f"'{k}' deve essere un numero")
        out[k] = v
    if "min" in out and "max" in out and out["min"] > out["max"]:
        raise RuleError("Il minimo non può superare il massimo")
    if rule.get("pattern"):
        p = str(rule["pattern"])
        if len(p) > MAX_PATTERN:
            raise RuleError(f"Formato troppo lungo (massimo {MAX_PATTERN} caratteri)")
        try:
            re.compile(p)
        except re.error as exc:
            raise RuleError(f"Formato non valido: {exc}") from exc
        out["pattern"] = p
    if rule.get("allowed"):
        vals = rule["allowed"]
        if not isinstance(vals, list) or not all(isinstance(x, (str, int, float)) for x in vals) or len(vals) > 200:
            raise RuleError("'allowed' deve essere un elenco di valori (massimo 200)")
        out["allowed"] = [str(x) for x in vals]
    if rule.get("message"):
        out["message"] = str(rule["message"]).strip()[:300]
    return out


def check_value(field: str, value: Any, rule: dict) -> str | None:
    """None se il valore rispetta la regola, altrimenti il messaggio per l'utente."""
    meta = FIELDS[field]
    label, kind = meta["label"], meta["kind"]
    msg = rule.get("message")
    empty = value is None or (isinstance(value, str) and not value.strip())
    if empty:
        return (msg or f"«{label}» è obbligatorio.") if rule.get("required") else None
    if kind in ("int", "number"):
        try:
            num = float(value)
        except (TypeError, ValueError):
            return msg or f"«{label}» deve essere un numero."
        if kind == "int" and not num.is_integer():
            return msg or f"«{label}» deve essere un numero intero."
        if "min" in rule and num < rule["min"]:
            return msg or f"«{label}» deve essere almeno {_fmt(rule['min'])}."
        if "max" in rule and num > rule["max"]:
            return msg or f"«{label}» deve essere al massimo {_fmt(rule['max'])}."
        text = _fmt(num)
    else:
        text = str(value).strip()
        if "min" in rule and len(text) < rule["min"]:
            return msg or f"«{label}» deve contenere almeno {_fmt(rule['min'])} caratteri."
        if "max" in rule and len(text) > rule["max"]:
            return msg or f"«{label}» può contenere al massimo {_fmt(rule['max'])} caratteri."
    if rule.get("pattern") and not re.fullmatch(rule["pattern"], text):
        return msg or f"«{label}» non ha il formato richiesto."
    if rule.get("allowed") and text not in rule["allowed"]:
        return msg or f"«{label}» deve essere uno di: {', '.join(rule['allowed'])}."
    return None


def _fmt(x) -> str:
    return str(int(x)) if float(x).is_integer() else str(x).replace(".", ",")


def effective_rules(db: Session, project_id: int) -> dict[str, dict]:
    """Regola in vigore per ogni campo: quella del Supervisor se c'è, altrimenti la predefinita."""
    from app.models import FieldRule
    custom = {r.field: r.rule for r in db.query(FieldRule).filter(FieldRule.project_id == project_id)}
    return {f: (custom.get(f) if f in custom else dict(meta["default"])) for f, meta in FIELDS.items()}


def enforce(db: Session, project_id: int, values: dict[str, Any]) -> None:
    """Verifica sul server: HTTP 422 con il messaggio del primo campo non valido."""
    from fastapi import HTTPException
    rules = effective_rules(db, project_id)
    for field, value in values.items():
        err = check_value(field, value, rules[field])
        if err:
            raise HTTPException(status_code=422, detail=err)
