"""Parametri del motore RepTech, per progetto, modificabili dal RepTech Supervisor.

Una riga per progetto nella tabella `reptech_params`; il campo `params` (JSON) contiene solo i
valori che il Supervisore ha salvato. Chi non ha una riga, o non ha un valore, usa il predefinito.

Per aggiungere un parametro basta una voce in `SPECS`: un oggetto con `default`, `label`,
`describe()` e `validate(name, value)` (che restituisce il valore normalizzato o solleva
`ParamError`). Lettura, salvataggio, API e registro delle attività non cambiano.

I valori salvati non cambiano i dati finché l'arricchimento non viene rilanciato («Ricalcola»).
`run_interlocutions` annota nella stessa riga, sotto la chiave riservata `_applied`, i valori con
cui ha ricostruito la tabella delle interlocuzioni: sono quelli riportati insieme ai dati (file
degli indicatori, report). Senza riga, o senza `_applied`, la tabella è stata costruita con i
predefiniti.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models import ReptechParams

APPLIED_KEY = "_applied"


class ParamError(ValueError):
    pass


@dataclass(frozen=True)
class IntParam:
    """Numero intero compreso tra `minimum` e `maximum`."""
    default: int
    minimum: int
    maximum: int
    label: str

    def describe(self) -> dict:
        return {"min": self.minimum, "max": self.maximum}

    def validate(self, name: str, value: Any) -> int:
        if isinstance(value, bool):
            ok = False
        elif isinstance(value, int):
            ok = True
        elif isinstance(value, float) and value.is_integer():
            value, ok = int(value), True
        elif isinstance(value, str) and value.strip().isdigit():
            value, ok = int(value.strip()), True
        else:
            ok = False
        if not ok or not (self.minimum <= value <= self.maximum):
            raise ParamError(f"«{self.label}»: inserire un numero intero tra {self.minimum} e {self.maximum}.")
        return value


SPECS: dict[str, IntParam] = {
    "response_window_days": IntParam(7, 1, 90, "Finestra di risposta (giorni)"),
    "reiteration_window_days": IntParam(7, 1, 90, "Finestra di reiterazione (giorni)"),
    "resolution_window_days": IntParam(14, 1, 90, "Finestra dell'esito (giorni)"),
}


def defaults() -> dict:
    return {k: s.default for k, s in SPECS.items()}


def limits() -> dict:
    return {k: s.describe() for k, s in SPECS.items()}


def validate(values: dict) -> dict:
    """Valori normalizzati dei parametri dati (anche solo alcuni). Parametro sconosciuto o valore
    non ammesso → `ParamError`."""
    unknown = sorted(k for k in values if k not in SPECS)
    if unknown:
        raise ParamError(f"Parametro non previsto: {', '.join(unknown)}.")
    return {k: SPECS[k].validate(k, v) for k, v in values.items()}


def _clean(stored: Any) -> dict:
    """Predefiniti con sopra i valori salvati validi (un valore non più ammesso vale il predefinito)."""
    out = defaults()
    for k, v in (stored or {}).items() if isinstance(stored, dict) else ():
        if k in SPECS:
            try:
                out[k] = SPECS[k].validate(k, v)
            except ParamError:
                pass
    return out


def get_row(db: Session, project_id: int) -> ReptechParams | None:
    return db.query(ReptechParams).filter(ReptechParams.project_id == project_id).first()


def load(db: Session, project_id: int) -> dict:
    """Parametri del progetto: quelli salvati, i predefiniti per il resto."""
    row = get_row(db, project_id)
    return _clean(row.params if row else None)


def applied(db: Session, project_id: int) -> dict:
    """Valori con cui la tabella delle interlocuzioni è stata ricostruita l'ultima volta."""
    row = get_row(db, project_id)
    return _clean((row.params or {}).get(APPLIED_KEY) if row else None)


def pending(db: Session, project_id: int) -> bool:
    """Vero se i valori salvati non sono ancora quelli dei dati: serve «Ricalcola»."""
    return load(db, project_id) != applied(db, project_id)


def save(db: Session, project_id: int, values: dict, who: str | None) -> tuple[dict, dict]:
    """Salva i parametri dati (gli altri restano come sono) → (valori prima, valori dopo)."""
    new = validate(values)
    row = get_row(db, project_id)
    before = _clean(row.params if row else None)
    if row is None:
        row = ReptechParams(project_id=project_id, params={})
        db.add(row)
    row.params = {**(row.params or {}), **new}
    row.updated_by, row.updated_at = who, datetime.now(timezone.utc)
    db.commit()
    return before, _clean(row.params)


def mark_applied(db: Session, project_id: int, values: dict) -> None:
    """Annota i valori usati dalla ricostruzione appena fatta (senza commit: lo fa chi chiama).
    Non crea la riga: senza riga i valori usati sono i predefiniti."""
    row = get_row(db, project_id)
    if row is None:
        return
    row.params = {**(row.params or {}), APPLIED_KEY: {k: values[k] for k in SPECS if k in values}}
    flag_modified(row, "params")
