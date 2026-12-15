"""Elenco degli account non privati di un progetto, gestito dal RepTech Supervisor.

Un autore di un post è «utente privato» se non è un ente, non è in questo elenco e la fonte non lo
dichiara con un tipo di account «non privato» (regola in `enrich.private_status`). Lo stesso utente
è la coppia fonte + account: le voci si confrontano sulle forme normalizzate (fonte senza maiuscole
né spazi ai bordi; account senza `@`, minuscolo), le stesse usate dal motore per reiterazioni e
risposte. Ogni voce ha una categoria obbligatoria; «testata» comprende i giornalisti.

Una modifica all'elenco non cambia i dati finché l'arricchimento non viene rilanciato («Ricalcola»):
ogni modifica lo annota (`params.touch_non_private`), così l'interfaccia, i file e i report dicono che
i dati vanno ricalcolati finché lo stadio degli enti non viene rieseguito.
"""
from __future__ import annotations

import csv
import io
import unicodedata

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import NonPrivateAccount
from app.reptech import params as rp
from app.reptech.enrich import norm_channel, norm_handle

CATEGORIES: dict[str, str] = {
    "testata": "Testata o giornalista",
    "azienda": "Azienda",
    "istituzione": "Istituzione",
    "associazione": "Associazione",
    "altro": "Altro",
}
MAX_CHANNEL = 64          # lunghezze massime, senza spazi ai bordi
MAX_HANDLE = 100
MAX_NOTE = 200
MAX_CSV_BYTES = 2 * 1024 * 1024
CSV_COLUMNS = ("fonte", "account", "categoria", "nota")       # la nota è facoltativa


class NonPrivateError(ValueError):
    """Voce non valida (il messaggio dice quale campo)."""


class DuplicateAccount(NonPrivateError):
    """La coppia fonte + account è già nell'elenco del progetto."""


def _text(value, what: str) -> str:
    """Valore testuale senza spazi ai bordi: assente → ""; non testo o con caratteri di controllo
    (NUL compreso, che PostgreSQL non accetta) → `NonPrivateError`."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise NonPrivateError(f"{what}: deve essere un testo.")
    value = value.strip()
    if any(unicodedata.category(ch) == "Cc" for ch in value):
        raise NonPrivateError(f"{what}: contiene caratteri di controllo.")
    return value


def _clean(channel, handle, category, note) -> tuple[str, str, str, str, str, str | None]:
    """(fonte, chiave della fonte, account, chiave dell'account, categoria, nota) oppure `NonPrivateError`.
    Fonte, account, categoria e nota devono essere testi (la nota può mancare)."""
    channel, handle = _text(channel, "Fonte"), _text(handle, "Account")
    ck, hk = norm_channel(channel), norm_handle(handle)
    if not ck or len(channel) > MAX_CHANNEL:
        raise NonPrivateError(f"Fonte mancante o più lunga di {MAX_CHANNEL} caratteri.")
    if not hk or len(handle) > MAX_HANDLE:
        raise NonPrivateError(f"Account mancante o più lungo di {MAX_HANDLE} caratteri.")
    if not isinstance(category, str) or category not in CATEGORIES:
        raise NonPrivateError("Categoria obbligatoria: una tra " + ", ".join(CATEGORIES) + ".")
    note = _text(note, "Nota") or None
    if note and len(note) > MAX_NOTE:
        raise NonPrivateError(f"La nota non può superare {MAX_NOTE} caratteri.")
    return channel, ck, handle, hk, category, note


def list_accounts(db: Session, project_id: int) -> list[NonPrivateAccount]:
    return (db.query(NonPrivateAccount).filter(NonPrivateAccount.project_id == project_id)
            .order_by(NonPrivateAccount.channel_key, NonPrivateAccount.handle_key).all())


def index(db: Session, project_id: int) -> dict[tuple[str, str], str]:
    """(fonte normalizzata, account normalizzato) → categoria: ciò che serve al motore."""
    q = db.query(NonPrivateAccount.channel_key, NonPrivateAccount.handle_key, NonPrivateAccount.category)
    return {(c, h): cat for c, h, cat in q.filter(NonPrivateAccount.project_id == project_id)}


def add(db: Session, project_id: int, channel, handle, category, note, who: str | None) -> NonPrivateAccount:
    channel, ck, handle, hk, category, note = _clean(channel, handle, category, note)
    if (ck, hk) in index(db, project_id):
        raise DuplicateAccount(f"L'account «{handle}» della fonte «{channel}» è già nell'elenco.")
    row = NonPrivateAccount(project_id=project_id, channel=channel, channel_key=ck, handle=handle, handle_key=hk,
                            category=category, note=note, created_by=who)
    db.add(row)
    rp.touch_non_private(db, project_id)          # i dati vanno ricalcolati
    try:
        db.commit()
    except IntegrityError as exc:          # inserito nel frattempo da un'altra richiesta
        db.rollback()
        raise DuplicateAccount(f"L'account «{handle}» della fonte «{channel}» è già nell'elenco.") from exc
    return row


def remove(db: Session, project_id: int, account_id: int) -> NonPrivateAccount | None:
    """Toglie la voce e la restituisce (per il registro); None se non è di questo progetto."""
    row = (db.query(NonPrivateAccount)
           .filter(NonPrivateAccount.project_id == project_id, NonPrivateAccount.id == account_id).first())
    if row is None:
        return None
    db.delete(row)
    rp.touch_non_private(db, project_id)
    db.commit()
    return row


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise NonPrivateError("Il file non è un testo CSV leggibile (codifica UTF-8).") from exc


def import_csv(db: Session, project_id: int, data: bytes, who: str | None) -> dict:
    """Carica le voci da un CSV con le colonne fonte, account, categoria, nota (intestazione nella
    prima riga, in qualsiasi ordine; separatore `;` o `,`; la nota può mancare).

    Le righe valide si aggiungono anche se altre non lo sono: quelle non valide tornano con numero di
    riga e motivo, i doppioni (di una voce già in elenco o di una riga precedente) si ignorano e si
    contano. File illeggibile o senza le colonne richieste → `NonPrivateError`, nulla aggiunto."""
    text = _decode(data)
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    delimiter = ";" if first.count(";") >= first.count(",") and ";" in first else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    try:
        rows = list(reader)
    except csv.Error as exc:            # per esempio un campo oltre il limite del modulo csv
        raise NonPrivateError(f"Il file non è un CSV leggibile: alla riga {reader.line_num} un campo è troppo "
                              "lungo o mal formato. Nessuna voce aggiunta.") from exc
    header_at = next((i for i, r in enumerate(rows) if any(c.strip() for c in r)), None)
    header = [c.strip().lower() for c in rows[header_at]] if header_at is not None else []
    if any(c not in header for c in CSV_COLUMNS[:3]):
        raise NonPrivateError("Il file deve avere nella prima riga le colonne fonte, account, categoria "
                              "(e, se serve, nota).")
    pos = {c: header.index(c) for c in CSV_COLUMNS if c in header}
    seen = set(index(db, project_id))
    added, duplicates, invalid = 0, 0, []
    for n, r in enumerate(rows[header_at + 1:], start=header_at + 2):       # numero di riga nel file, da 1
        if not any(c.strip() for c in r):
            continue
        if len(r) > len(header):
            invalid.append({"line": n, "error": f"Troppe colonne: attese {len(header)}, trovate {len(r)}."})
            continue
        cell = {c: (r[i] if i < len(r) else "") for c, i in pos.items()}
        try:
            channel, ck, handle, hk, category, note = _clean(
                cell["fonte"], cell["account"], cell["categoria"].strip().lower(), cell.get("nota"))
        except NonPrivateError as exc:
            invalid.append({"line": n, "error": str(exc)})
            continue
        if (ck, hk) in seen:
            duplicates += 1
            continue
        seen.add((ck, hk))
        db.add(NonPrivateAccount(project_id=project_id, channel=channel, channel_key=ck, handle=handle,
                                 handle_key=hk, category=category, note=note, created_by=who))
        added += 1
    if added:
        rp.touch_non_private(db, project_id)
    db.commit()
    return {"added": added, "duplicates": duplicates, "invalid": invalid}
