"""Job giornalieri dei requisiti di servizio, da schedulare (cron, Container Apps Job).

    python -m app.service_cli import-users <file>       anagrafica utenti della Banca (RNF-INT-OBB-004)
    python -m app.service_cli import-roles <file>       ruoli (RNF-INT-OBB-005)
    python -m app.service_cli inbox <cartella>          elabora i file depositati dal client MFT:
                                                        prima *utenti*/*anagrafica*, poi *ruoli*;
                                                        i file elaborati passano in <cartella>/elaborati
    python -m app.service_cli password-notices          preavviso di scadenza delle password (RNF-SEC-OBB-003)

`--org <id>` sceglie l'organizzazione (default: l'unica presente). Codice di uscita 0 = esito ok,
1 = parziale, 2 = respinto o errore: così lo scheduler segnala i flussi non andati a buon fine.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path


def _org_id(db, wanted: int | None) -> int:
    from app.models import Organization
    if wanted is not None:
        return wanted
    ids = [i for (i,) in db.query(Organization.id).order_by(Organization.id)]
    if len(ids) != 1:
        raise SystemExit(f"Organizzazioni presenti: {ids or 'nessuna'}. Indicare --org <id>.")
    return ids[0]


def _import(db, org_id: int, kind: str, path: Path) -> int:
    from app.service import directory
    res = directory.run(db, org_id, kind, path.read_bytes(), filename=path.name, origin="flusso", who="flusso giornaliero")
    print(json.dumps({k: res[k] for k in ("kind", "filename", "outcome", "counts")}, ensure_ascii=False))
    for e in res["errors"][:20]:
        print(f"  riga {e['row'] or '-'}: {e['error']}", file=sys.stderr)
    return {"ok": 0, "partial": 1}.get(res["outcome"], 2)


def _kind_of(name: str) -> str | None:
    n = name.lower()
    if "ruol" in n or "role" in n:
        return "roles"
    if "utent" in n or "anagraf" in n or "user" in n:
        return "users"
    return None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="app.service_cli")
    p.add_argument("--org", type=int, default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("import-users", "import-roles"):
        sub.add_parser(name).add_argument("file", type=Path)
    sub.add_parser("inbox").add_argument("dir", type=Path)
    sub.add_parser("password-notices")
    args = p.parse_args(argv)

    from app.db import SessionLocal
    db = SessionLocal()
    try:
        if args.cmd == "password-notices":
            from app.email.org_config import RecipientOrgSender
            from app.security import password_policy
            print(json.dumps({"sent": password_policy.notify_expiring(db, RecipientOrgSender(db))}))
            return 0
        org_id = _org_id(db, args.org)
        if args.cmd in ("import-users", "import-roles"):
            return _import(db, org_id, "users" if args.cmd == "import-users" else "roles", args.file)
        files = sorted(f for f in args.dir.iterdir() if f.is_file() and _kind_of(f.name))
        files.sort(key=lambda f: 0 if _kind_of(f.name) == "users" else 1)     # prima l'anagrafica, poi i ruoli
        if not files:
            print(json.dumps({"files": 0}))
            return 0
        done = args.dir / "elaborati"
        done.mkdir(exist_ok=True)
        worst = 0
        for f in files:
            worst = max(worst, _import(db, org_id, _kind_of(f.name), f))
            f.rename(done / f"{datetime.now():%Y%m%d-%H%M%S}-{f.name}")
        return worst
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
