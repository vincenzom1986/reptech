"""Parametri del motore RepTech, per progetto, modificabili dal RepTech Supervisor.

Una riga per progetto nella tabella `reptech_params`; il campo `params` (JSON) contiene solo i
valori che il Supervisore ha salvato. Chi non ha una riga, o non ha un valore, usa il predefinito.

Per aggiungere un parametro basta una voce in `SPECS`: un oggetto con `default`, `label`,
`describe()` e `validate(name, value)` (che restituisce il valore normalizzato o solleva
`ParamError`). Lettura, salvataggio, API e registro delle attività non cambiano. I tipi previsti
sono il numero intero (`IntParam`, le finestre di tempo) e la lista di testi (`StrListParam`).

I valori salvati non cambiano i dati finché l'arricchimento non viene rilanciato («Ricalcola»).
Ogni stadio annota nella stessa riga, sotto la chiave riservata `_applied`, i valori che ha usato:
`run_interlocutions` le finestre con cui ha ricostruito la tabella delle interlocuzioni
(`WINDOW_KEYS`), `run_entities` i tipi di account non privati con cui ha deciso chi è utente privato
(`ENTITY_STAGE_KEYS`). Sono i valori riportati insieme ai dati (file degli indicatori, report).
Senza riga, o senza `_applied`, i dati sono stati calcolati con i predefiniti.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models import ReptechParams

APPLIED_KEY = "_applied"
_ASCII_DIGITS = re.compile(r"[0-9]+")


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
        elif isinstance(value, str) and _ASCII_DIGITS.fullmatch(value.strip()):
            value, ok = int(value.strip()), True       # solo cifre ASCII: «²» o «٣» non sono numeri qui
        else:
            ok = False
        if not ok or not (self.minimum <= value <= self.maximum):
            raise ParamError(f"«{self.label}»: inserire un numero intero tra {self.minimum} e {self.maximum}.")
        return value


@dataclass(frozen=True)
class StrListParam:
    """Lista di testi brevi, confrontati senza maiuscole né spazi ai bordi: si salvano già in quella
    forma, senza ripetizioni e nell'ordine dato. La lista vuota è ammessa."""
    default: tuple[str, ...]
    label: str
    max_items: int = 50
    max_length: int = 64

    def describe(self) -> dict:
        return {"type": "list", "max_items": self.max_items, "max_length": self.max_length}

    def validate(self, name: str, value: Any) -> list[str]:
        err = ParamError(f"«{self.label}»: inserire un elenco di al massimo {self.max_items} valori di testo "
                         f"non vuoti, ciascuno di al massimo {self.max_length} caratteri.")
        if not isinstance(value, (list, tuple)) or len(value) > self.max_items:
            raise err
        out: list[str] = []
        for v in value:
            if not isinstance(v, str) or not v.strip() or len(v.strip()) > self.max_length:
                raise err
            v = v.strip().lower()
            if v not in out:
                out.append(v)
        return out


# Tipi di account che le fonti dichiarano per gli account che non sono di persone private
NON_PRIVATE_AUTHOR_TYPES = ("business", "company", "organization", "brand", "media", "government", "azienda",
                            "organizzazione", "istituzione", "testata")

SPECS: dict[str, IntParam | StrListParam] = {
    "response_window_days": IntParam(7, 1, 90, "Finestra di risposta (giorni)"),
    "reiteration_window_days": IntParam(7, 1, 90, "Finestra di reiterazione (giorni)"),
    "resolution_window_days": IntParam(14, 1, 90, "Finestra dell'esito (giorni)"),
    "non_private_author_types": StrListParam(NON_PRIVATE_AUTHOR_TYPES, "Tipi di account non privati"),
}
# chi applica che cosa: le finestre la ricostruzione delle interlocuzioni, il resto lo stadio degli enti
WINDOW_KEYS = ("response_window_days", "reiteration_window_days", "resolution_window_days")
ENTITY_STAGE_KEYS = ("non_private_author_types",)


def defaults() -> dict:
    return {k: list(s.default) if isinstance(s.default, tuple) else s.default for k, s in SPECS.items()}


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
    """Valori con cui i dati sono stati calcolati l'ultima volta (da ciascuno stadio per i suoi)."""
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


def mark_applied(db: Session, project_id: int, values: dict, keys: tuple[str, ...] = WINDOW_KEYS) -> None:
    """Annota i valori `keys` usati dallo stadio appena eseguito (senza commit: lo fa chi chiama);
    quelli annotati dagli altri stadi restano. Non crea la riga: senza riga i valori usati sono i
    predefiniti."""
    row = get_row(db, project_id)
    if row is None:
        return
    before = (row.params or {}).get(APPLIED_KEY)
    kept = {k: v for k, v in before.items() if k in SPECS and k not in keys} if isinstance(before, dict) else {}
    row.params = {**(row.params or {}), APPLIED_KEY: {**kept, **{k: values[k] for k in keys if k in values}}}
    flag_modified(row, "params")
