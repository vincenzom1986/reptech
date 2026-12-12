"""Flussi di anagrafica utenti e ruoli forniti dalla Banca (RNF-INT-OBB-004/005).

Due file, entrambi «completi» (non a delta): l'anagrafica dice chi esiste, il file dei ruoli dice
chi è RepTech User o RepTech Supervisor. Il tracciato è configurabile (`app/service/config.py`)
perché le specifiche arrivano nella fase di impianto. Regole:

- chiave dell'utente = e-mail aziendale in minuscolo (RNF-ID-OBB-002);
- le utenze locali del Fornitore non vengono mai toccate;
- controlli sintattici sul file (formato, campi obbligatori): se falliscono non si applica nulla;
- controlli semantici per riga (e-mail non valida, duplicati, ruolo sconosciuto, utente non in
  anagrafica): la riga è scartata e l'esito è «parziale»;
- un file che toglierebbe più di `max_removal_pct` % degli utenti o dei ruoli è respinto per intero
  (file troncato o sbagliato);
- gli utenti non più presenti sono disattivati, non cancellati; chi non ha ruoli nel file resta
  senza ruolo e non entra. In entrambi i casi le sessioni aperte vengono chiuse;
- ogni elaborazione lascia una riga in `directory_import` e un evento nel registro di sicurezza.
"""
from __future__ import annotations

import csv
import io
import json
from typing import Any
from xml.etree import ElementTree as ET

from sqlalchemy.orm import Session

from app.models import DirectoryImport, Session as DbSession, User
from app.security import audit
from app.service import config as service_config
from app.service.config import EMAIL_RE

NO_PASSWORD = "!"          # hash inutilizzabile: gli utenti della Banca entrano solo in federazione
MAX_BYTES = 20 * 1024 * 1024
MAX_ERRORS = 200
ROLE_LABEL = {"admin": "RepTech Supervisor", "member": "RepTech User", "none": "nessun ruolo"}


class FileRejected(ValueError):
    """Errore sintattico: il file non è elaborabile e non viene applicato nulla."""


def _xml_rows(text: str, record: str) -> list[dict]:
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise FileRejected("Il file XML contiene dichiarazioni DOCTYPE/ENTITY, non ammesse.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise FileRejected(f"Il file XML non è ben formato ({exc}).") from exc
    local = lambda tag: tag.rsplit("}", 1)[-1]  # noqa: E731
    rows = []
    for el in root.iter():
        if local(el.tag) == record:
            row = {k: v for k, v in el.attrib.items()}
            row.update({local(c.tag): (c.text or "").strip() for c in el})
            rows.append(row)
    return rows


def parse(content: bytes, fmt: dict) -> list[dict[str, str]]:
    """Righe del file come dizionari campo → valore (stringhe). Solleva FileRejected."""
    if not content or not content.strip():
        raise FileRejected("Il file è vuoto.")
    if len(content) > MAX_BYTES:
        raise FileRejected("Il file supera la dimensione massima di 20 MB.")
    try:
        text = content.decode(fmt.get("encoding") or "utf-8-sig")
    except (UnicodeDecodeError, LookupError) as exc:
        raise FileRejected(f"Il file non è leggibile con la codifica «{fmt.get('encoding')}».") from exc
    text = text.lstrip("﻿")
    kind = fmt["format"]
    if kind == "csv":
        reader = csv.DictReader(io.StringIO(text), delimiter=fmt.get("delimiter") or ";")
        if not reader.fieldnames:
            raise FileRejected("Nel file CSV manca la riga di intestazione.")
        rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items() if k is not None} for r in reader]
    elif kind == "json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise FileRejected(f"Il file JSON non è valido ({exc.msg}, riga {exc.lineno}).") from exc
        if isinstance(data, dict):
            data = data.get(fmt.get("records") or "", None)
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            raise FileRejected(f"Nel file JSON serve un elenco di oggetti (direttamente o sotto «{fmt.get('records')}»).")
        rows = [{str(k): "" if v is None else str(v).strip() for k, v in r.items()} for r in data]
    elif kind == "xml":
        rows = _xml_rows(text, fmt.get("record") or "")
    else:
        raise FileRejected(f"Formato non previsto: «{kind}».")
    if not rows:
        raise FileRejected("Il file non contiene righe.")
    return rows


def _require(rows: list[dict], fields: list[str]) -> None:
    present = set().union(*(r.keys() for r in rows))
    missing = [f for f in fields if f not in present]
    if missing:
        raise FileRejected("Nel file mancano i campi obbligatori: " + ", ".join(missing) + ".")


def _bank_users(db: Session, org_id: int) -> dict[str, User]:
    return {u.email: u for u in db.query(User).filter(User.org_id == org_id, User.source == "bank")}


def _close_sessions(db: Session, user: User) -> None:
    db.query(DbSession).filter(DbSession.user_id == user.id).delete(synchronize_session=False)


def _too_many(removed: int, total: int, pct: int, what: str) -> None:
    if total and removed * 100 > pct * total:
        raise FileRejected(f"Il file toglierebbe {what} a {removed} utenti su {total} (oltre il {pct}%): "
                           "sembra incompleto e non è stato applicato.")


def plan_users(db: Session, org_id: int, rows: list[dict], cfg: dict) -> tuple[dict, list[dict], list]:
    """Cosa cambierebbe applicando l'anagrafica: (conteggi, errori di riga, operazioni)."""
    f = cfg["users"]
    _require(rows, [f["email_field"]])
    errors, seen, ops = [], {}, []
    for n, r in enumerate(rows, start=1):
        email = r.get(f["email_field"], "").strip().lower()
        if not EMAIL_RE.match(email):
            errors.append({"row": n, "error": f"e-mail non valida: «{email or 'vuota'}»"})
            continue
        if email in seen:
            errors.append({"row": n, "error": f"e-mail ripetuta (già alla riga {seen[email]}): {email}"})
            continue
        seen[email] = n
        name = " ".join(r.get(k, "").strip() for k in f["name_fields"]).strip() or email
        attrs = {k: v for k, v in r.items() if k != f["email_field"] and k not in f["name_fields"] and v != ""}
        ops.append((email, name[:255], attrs, n))
    if not ops:
        raise FileRejected("Nessuna riga valida nel file: " + "; ".join(e["error"] for e in errors[:3]))
    existing = {u.email: u for u in db.query(User).filter(User.email.in_([o[0] for o in ops]))}
    bank = _bank_users(db, org_id)
    counts = dict.fromkeys(("created", "updated", "reactivated", "deactivated", "unchanged"), 0)
    todo = []
    for email, name, attrs, n in ops:
        u = existing.get(email)
        if u is None:
            counts["created"] += 1
            todo.append(("create", email, name, attrs))
        elif u.source != "bank" or u.org_id != org_id:
            errors.append({"row": n, "error": f"{email}: esiste già come utenza locale, non modificata dal file"})
        elif not u.active:
            counts["reactivated"] += 1
            todo.append(("update", u, name, attrs))
        elif u.name != name or (u.attributes or {}) != attrs:
            counts["updated"] += 1
            todo.append(("update", u, name, attrs))
        else:
            counts["unchanged"] += 1
    gone = [u for e, u in bank.items() if e not in seen and u.active]
    counts["deactivated"] = len(gone)
    _too_many(len(gone), sum(1 for u in bank.values() if u.active), int(cfg["max_removal_pct"]), "l'accesso")
    todo += [("deactivate", u, None, None) for u in gone]
    return counts, errors, todo


def plan_roles(db: Session, org_id: int, rows: list[dict], cfg: dict) -> tuple[dict, list[dict], list]:
    f = cfg["roles"]
    _require(rows, [f["email_field"], f["role_field"]])
    user_codes = {c.upper() for c in f["user_codes"]}
    sup_codes = {c.upper() for c in f["supervisor_codes"]}
    bank = _bank_users(db, org_id)
    errors, wanted = [], {}
    for n, r in enumerate(rows, start=1):
        email = r.get(f["email_field"], "").strip().lower()
        code = r.get(f["role_field"], "").strip().upper()
        if not EMAIL_RE.match(email):
            errors.append({"row": n, "error": f"e-mail non valida: «{email or 'vuota'}»"})
        elif code not in user_codes and code not in sup_codes:
            errors.append({"row": n, "error": f"{email}: ruolo sconosciuto «{code or 'vuoto'}»"})
        elif email not in bank:
            errors.append({"row": n, "error": f"{email}: utente non presente nell'anagrafica della Banca"})
        elif not bank[email].active:
            errors.append({"row": n, "error": f"{email}: utente non più presente nell'anagrafica (disattivato)"})
        else:
            role = "admin" if code in sup_codes else "member"
            if wanted.get(email) != "admin":          # Supervisor comprende le abilitazioni dello User
                wanted[email] = role
    if not wanted and errors:
        raise FileRejected("Nessuna riga valida nel file: " + "; ".join(e["error"] for e in errors[:3]))
    counts = dict.fromkeys(("assigned", "changed", "removed", "unchanged"), 0)
    todo = []
    for email, u in bank.items():
        new = wanted.get(email, "none")
        if u.role == new:
            counts["unchanged"] += 1
            continue
        counts["removed" if new == "none" else "assigned" if u.role == "none" else "changed"] += 1
        todo.append(("role", u, new, None))
    _too_many(counts["removed"], sum(1 for u in bank.values() if u.role != "none"),
              int(cfg["max_removal_pct"]), "il ruolo")
    return counts, errors, todo


def _apply(db: Session, org_id: int, todo: list) -> None:
    for op, a, b, c in todo:
        if op == "create":
            db.add(User(org_id=org_id, email=a, name=b, attributes=c, password_hash=NO_PASSWORD, role="none",
                        email_verified=True, source="bank", active=True))
        elif op == "update":
            a.name, a.attributes, a.active = b, c, True
        elif op == "deactivate":
            a.active = False
            _close_sessions(db, a)
        elif op == "role":
            a.role = b
            _close_sessions(db, a)     # il nuovo ruolo vale dal prossimo accesso


def run(db: Session, org_id: int, kind: str, content: bytes, *, filename: str | None = None,
        origin: str = "upload", who: str | None = None, user=None, dry_run: bool = False) -> dict[str, Any]:
    """Elabora un file di anagrafica (`users`) o di ruoli (`roles`) e ne registra l'esito.
    Con `dry_run` calcola solo l'anteprima (niente modifiche, niente registrazione)."""
    if kind not in ("users", "roles"):
        raise ValueError(kind)
    cfg = service_config.load(db, org_id)["directory"]
    counts, errors, todo, outcome = {}, [], [], "ok"
    try:
        rows = parse(content, cfg[kind])
        counts, errors, todo = (plan_users if kind == "users" else plan_roles)(db, org_id, rows, cfg)
        counts["rows"] = len(rows)
        if errors:
            outcome = "partial"
    except FileRejected as exc:
        outcome, errors = "rejected", [{"row": None, "error": str(exc)}]
    counts["errors"] = len(errors)
    result = {"kind": kind, "outcome": outcome, "counts": counts, "errors": errors[:MAX_ERRORS],
              "filename": filename, "dry_run": dry_run}
    if dry_run:
        db.rollback()
        return result
    if outcome != "rejected":
        _apply(db, org_id, todo)
    row = DirectoryImport(org_id=org_id, kind=kind, filename=filename, origin=origin, outcome=outcome,
                          counts=counts, errors=errors[:MAX_ERRORS], run_by=who)
    db.add(row)
    db.commit()
    audit.record(db, "directory.import", outcome="fail" if outcome == "rejected" else "ok", org_id=org_id,
                 user=user, detail={"kind": kind, "file": filename, "origin": origin, "outcome": outcome, **counts})
    result["id"] = row.id
    return result
