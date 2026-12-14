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

Dati da ricalcolare (`pending_reasons`): oltre ai valori salvati non applicati, contano la versione
delle regole del motore (`RULES_VERSION`, annotata da ciascuno stadio: dopo un aggiornamento del
software che cambia le regole i dati esistenti vanno ricalcolati) e le modifiche all'elenco degli
account non privati (`NON_PRIVATE_REV_KEY`, azzerata dal ricalcolo dello stadio degli enti) e le
valutazioni per ente ancora da fare sui contenuti già classificati (`pending_evaluations`, I4, D5).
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
# Versione delle regole di calcolo del motore (stadio degli enti e ricostruzione delle interlocuzioni):
# va cambiata a ogni rilascio che cambia una regola. Ciascuno stadio la annota in `_applied` sotto
# `RULES_KEY` ({stadio: versione}); dati calcolati con un'altra versione, o senza, vanno ricalcolati.
RULES_VERSION = "2026-12-15"
RULES_KEY = "_rules_version"
STAGES = ("entities", "interlocutions")
# Revisione dell'elenco degli account non privati: cresce a ogni modifica (chiave del JSON, fuori da
# `_applied`); lo stadio degli enti annota in `_applied` quella letta all'inizio dell'esecuzione.
NON_PRIVATE_REV_KEY = "_non_private_rev"
# Motivi per cui i dati vanno ricalcolati, nell'ordine in cui si mostrano
# (l'etichetta di `valutazioni` si compone con il numero in `reason_label`)
PENDING_REASONS = {"regole": "regole del motore aggiornate", "parametri": "parametri modificati",
                   "elenco": "elenco account non privati modificato",
                   "valutazioni": "valutazioni per ente da fare"}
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


def pending_reasons(db: Session, project_id: int) -> list[str]:
    """Motivi (chiavi di `PENDING_REASONS`, in quell'ordine) per cui i dati del progetto non sono
    quelli che darebbe «Ricalcola» adesso: lista vuota se sono aggiornati.
    - `regole`: almeno uno stadio non ha annotato la versione corrente delle regole (anche: progetto
      mai ricalcolato, o ricalcolato prima che la versione esistesse);
    - `parametri`: i valori salvati non sono quelli applicati;
    - `elenco`: l'elenco degli account non privati è cambiato dopo l'ultimo stadio degli enti;
    - `valutazioni`: ci sono coppie contenuto + ente da valutare su contenuti già classificati
      (`pending_evaluations`, D5)."""
    return _reasons(db, project_id)[0]


def _reasons(db: Session, project_id: int) -> tuple[list[str], int]:
    """(motivi, valutazioni per ente da fare): un solo conteggio per chi compone anche le etichette."""
    row = get_row(db, project_id)
    stored = (row.params or {}) if row is not None and isinstance(row.params, dict) else {}
    used = stored.get(APPLIED_KEY) if isinstance(stored.get(APPLIED_KEY), dict) else {}
    versions = used.get(RULES_KEY) if isinstance(used.get(RULES_KEY), dict) else {}
    out = []
    if any(versions.get(s) != RULES_VERSION for s in STAGES):
        out.append("regole")
    if _clean(stored) != _clean(used):
        out.append("parametri")
    if (stored.get(NON_PRIVATE_REV_KEY) or 0) != (used.get(NON_PRIVATE_REV_KEY) or 0):
        out.append("elenco")
    evaluations = pending_evaluations(db, project_id)
    if evaluations:
        out.append("valutazioni")
    return out, evaluations


def pending_evaluations(db: Session, project_id: int) -> int:
    """Valutazioni per ente da fare (I4, D5): coppie contenuto + ente che «Ricalcola» classificherebbe
    (gli stessi candidati di `classifier._pairs_to_classify`: contenuto di un utente verso un ente,
    non escluso, con testo, coppia con `classified_at` vuoto, esclusa la coppia principale di un
    contenuto che ha già un giudizio), limitate ai contenuti già classificati
    (`MentionEnrichment.classified_at` non vuoto). I contenuti mai classificati non contano: sono
    il lavoro ordinario della classificazione, non dati da ricalcolare. Una sola COUNT, senza
    caricare righe."""
    from sqlalchemy import func

    from app.models import MentionEnrichment, MentionEntity
    from app.reptech.classifier import _pairs_to_classify    # import qui: evita il ciclo di import
    return (_pairs_to_classify(db, project_id)
            .filter(MentionEnrichment.classified_at.isnot(None))
            .with_entities(func.count(MentionEntity.id)).scalar() or 0)


def reason_label(reason: str, evaluations: int = 0) -> str:
    """Etichetta del motivo; quella di `valutazioni` riporta il numero («1 valutazione per ente da
    fare», «N valutazioni per ente da fare»)."""
    if reason != "valutazioni":
        return PENDING_REASONS[reason]
    if evaluations == 1:
        return "1 valutazione per ente da fare"
    return f"{evaluations} {PENDING_REASONS[reason]}"


def pending(db: Session, project_id: int) -> bool:
    """Vero se i dati vanno ricalcolati (vedi `pending_reasons`): serve «Ricalcola»."""
    return bool(pending_reasons(db, project_id))


def pending_out(db: Session, project_id: int) -> dict:
    """Per le API: `pending_recalc` e i motivi con la loro etichetta."""
    reasons, evaluations = _reasons(db, project_id)
    return {"pending_recalc": bool(reasons),
            "pending_reasons": [{"id": r, "label": reason_label(r, evaluations)} for r in reasons]}


def pending_text(db: Session, project_id: int) -> str:
    """Stato dei dati per file e report."""
    reasons, evaluations = _reasons(db, project_id)
    if not reasons:
        return "aggiornati all'ultimo ricalcolo"
    return f"dati da ricalcolare ({', '.join(reason_label(r, evaluations) for r in reasons)}): serve «Ricalcola»"


def non_private_revision(db: Session, project_id: int) -> int:
    row = get_row(db, project_id)
    v = (row.params or {}).get(NON_PRIVATE_REV_KEY) if row is not None and isinstance(row.params, dict) else None
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def touch_non_private(db: Session, project_id: int) -> None:
    """Annota che l'elenco degli account non privati è cambiato (senza commit: lo fa chi chiama, nella
    stessa transazione della modifica). Crea la riga dei parametri se manca, senza valori salvati."""
    row = _row_for_update(db, project_id)
    row.params = {**(row.params or {}), NON_PRIVATE_REV_KEY: non_private_revision(db, project_id) + 1}
    flag_modified(row, "params")


def _row_for_update(db: Session, project_id: int) -> ReptechParams:
    row = get_row(db, project_id)
    if row is None:
        row = ReptechParams(project_id=project_id, params={})
        db.add(row)
        db.flush()
    return row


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


def mark_applied(db: Session, project_id: int, values: dict, keys: tuple[str, ...] = WINDOW_KEYS,
                 stage: str = "interlocutions", non_private_rev: int | None = None) -> None:
    """Annota i valori `keys` usati dallo stadio `stage` appena eseguito e la versione delle regole con
    cui ha calcolato (senza commit: lo fa chi chiama); quelli annotati dagli altri stadi restano. Lo
    stadio degli enti annota anche la revisione dell'elenco degli account non privati che ha letto
    (`non_private_rev`). Crea la riga se manca (senza valori salvati: solo `_applied`)."""
    row = _row_for_update(db, project_id)
    before = (row.params or {}).get(APPLIED_KEY)
    before = before if isinstance(before, dict) else {}
    kept = {k: v for k, v in before.items() if k in SPECS and k not in keys}
    versions = dict(before.get(RULES_KEY)) if isinstance(before.get(RULES_KEY), dict) else {}
    versions[stage] = RULES_VERSION
    used = {**kept, **{k: values[k] for k in keys if k in values}, RULES_KEY: versions}
    rev = non_private_rev if non_private_rev is not None else before.get(NON_PRIVATE_REV_KEY)
    if rev:
        used[NON_PRIVATE_REV_KEY] = rev
    row.params = {**(row.params or {}), APPLIED_KEY: used}
    flag_modified(row, "params")
