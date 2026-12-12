"""Preparazione della demo RepTech in un comando (dati dimostrativi, enti di FANTASIA).

Crea (o ricrea con `--reset`) un progetto RepTech su un'istanza in esecuzione, usando gli stessi
percorsi dell'interfaccia: caricamento dei dizionari (Enti demo + Tematico proxy, "Applica subito"),
piccolo elenco dimostrativo di account non privati (scelti tra gli autori dell'export, così la
distinzione tra utenti privati e non privati si vede nei dati), export sintetico con thread,
risposte, seguiti, ondata negativa e rassegne → preview → confirm →
arricchimento (enti, esclusioni, sentiment, topic, interlocuzioni ed esiti) → run dei topic generali
accodata per il worker ML.

    REPTECH_DEMO_PASSWORD=... python -m reptech_ml.demo_seed --url http://localhost:8003 \\
        --email admin@example.org --reset

La password si legge da REPTECH_DEMO_PASSWORD (o viene chiesta): mai sulla riga di comando.
Il sentiment usa il modello LLM di default dell'organizzazione se c'è una chiave in Impostazioni,
altrimenti il classificatore lessicale di ripiego (dichiarato nell'interfaccia).
"""
from __future__ import annotations

import argparse
import csv
import getpass
import os
import sys
import tempfile
import time
from pathlib import Path

from reptech_ml.dictionaries import load_entities
from reptech_ml.synthetic import synthetic_reptech_export

DATA = Path(__file__).resolve().parents[1] / "data"
ENTI = DATA / "demo" / "enti_demo.json"
TEMATICO = DATA / "dizionario_tematico_proxy.json"
DEFAULT_NAME = "RepTech demo"


# categorie dell'elenco dimostrativo degli account non privati: le prime due ad autori a cui l'ente ha
# risposto (così cambia anche «risposte a utenti privati»), le altre due ad autori senza risposta
DEMO_NON_PRIVATE_CATEGORIES = ("testata", "azienda", "istituzione", "associazione")


class SeedError(RuntimeError):
    pass


def demo_non_private_accounts(csv_path, entities) -> list[dict]:
    """Elenco dimostrativo degli account non privati, scelto tra gli autori che l'export contiene
    davvero e sempre allo stesso modo (stesso file → stesse voci). Si scorrono le righe nell'ordine
    del file: i primi due autori di post a cui un ente ha risposto in modo diretto (Parent Post Id)
    e i primi due tra gli altri. Mai account degli enti né testate degli articoli. L'export non
    viene toccato."""
    with Path(csv_path).open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    entity_handles = {h.strip().lstrip("@").lower() for e in entities for hs in e.accounts.values() for h in hs}

    def is_entity(r):
        return r["Author"].strip().lstrip("@").lower() in entity_handles

    answered_ids = {r["Parent Post Id"] for r in rows if r["Parent Post Id"] and is_entity(r)}
    answered, others = [], []          # (fonte, account) nell'ordine di prima comparsa
    for r in rows:
        key = (r["Channel"], r["Author"])
        if r["Channel"] == "News" or is_entity(r) or not r["Author"].strip():
            continue
        if r["Id"] in answered_ids and key not in answered:
            answered.append(key)
    for r in rows:
        key = (r["Channel"], r["Author"])
        if r["Channel"] == "News" or is_entity(r) or not r["Author"].strip():
            continue
        if key not in answered and key not in others:
            others.append(key)
    picked = answered[:2] + others[:2]
    return [{"channel": ch, "handle": author, "category": cat, "note": "dato dimostrativo"}
            for (ch, author), cat in zip(picked, DEMO_NON_PRIVATE_CATEGORIES)]


def _ok(r, what: str):
    if r.status_code >= 400:
        raise SeedError(f"{what}: HTTP {r.status_code} {r.text[:300]}")
    return r


def seed(client, *, name: str = DEFAULT_NAME, users: int = 1500, months: int = 12, seed_value: int = 7,
         reset: bool = False, wait: bool = True, timeout: float = 900, log=print) -> dict:
    """Esegue la preparazione con un client HTTP già autenticato (httpx.Client o TestClient)."""
    existing = [p for p in _ok(client.get("/projects"), "elenco progetti").json() if p["name"] == name]
    if existing and not reset:
        raise SeedError(f"Esiste già un progetto '{name}' (id {existing[0]['id']}): usa --reset per ricrearlo")
    for p in existing:
        _ok(client.delete(f"/projects/{p['id']}"), "cancellazione progetto")
        log(f"progetto {p['id']} '{name}' eliminato")
    pid = _ok(client.post("/projects", json={"name": name, "kind": "reptech"}), "creazione progetto").json()["id"]
    log(f"progetto {pid} '{name}' creato")
    for kind, path in (("enti", ENTI), ("tematico", TEMATICO)):
        with path.open("rb") as fh:
            r = _ok(client.post(f"/projects/{pid}/reptech/dictionaries",
                                data={"kind": kind, "apply_now": "true", "note": "dati dimostrativi"},
                                files={"file": (path.name, fh, "application/json")}), f"dizionario {kind}").json()
        if r.get("status") != "valid":
            raise SeedError(f"dizionario {kind} non valido: {r}")
        log(f"dizionario {kind}: valido")
    with tempfile.TemporaryDirectory() as tmp:
        entities = load_entities(ENTI)
        csv_path = synthetic_reptech_export(Path(tmp) / "reptech_demo.csv", entities, users,
                                            months=months, seed=seed_value)
        # prima dell'import: l'arricchimento che parte con la conferma trova già l'elenco
        accounts = demo_non_private_accounts(csv_path, entities)
        for a in accounts:
            _ok(client.post(f"/projects/{pid}/reptech/non-private-accounts", json=a), "account non privato")
        log("account non privati (dimostrativi): "
            + ", ".join(f"{a['handle']} su {a['channel']} ({a['category']})" for a in accounts))
        with csv_path.open("rb") as fh:
            prev = _ok(client.post(f"/projects/{pid}/ingest/preview",
                                   files={"files": ("reptech_demo.csv", fh, "text/csv")}), "preview").json()
    fp = prev["files"][0]
    mapping = {x["column"]: x["canonical_field"] for x in fp["proposed_mapping"] if x["canonical_field"]}
    res = _ok(client.post(f"/projects/{pid}/ingest/confirm",
                          json={"upload_id": prev["upload_id"], "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]}),
              "confirm").json()
    rows = res["results"][0]["rows_ok"]
    log(f"import: {rows} righe")
    out = {"project_id": pid, "rows": rows, "enrich": None, "non_private_accounts": len(accounts)}
    if wait:
        t0 = time.time()
        while True:
            st = _ok(client.get(f"/projects/{pid}/reptech/enrich/status"), "stato arricchimento").json()
            if st.get("status") in ("done", "error"):
                break
            if time.time() - t0 > timeout:
                raise SeedError(f"arricchimento non concluso in {timeout:.0f} s: {st}")
            time.sleep(1)
        out["enrich"] = st
        log(f"arricchimento: {st.get('status')} in {time.time() - t0:.1f} s"
            + (f" — {st['warning']}" if st.get("warning") else ""))
        if st.get("status") == "error":
            raise SeedError(f"arricchimento fallito: {st.get('error')}")
    return out


def main(argv: list[str] | None = None) -> int:
    import httpx
    ap = argparse.ArgumentParser(description="Prepara il progetto dimostrativo RepTech su un'istanza in esecuzione.")
    ap.add_argument("--url", default=os.environ.get("REPTECH_DEMO_URL", "http://localhost:8003"),
                    help="URL del backend (senza /api se si punta direttamente a uvicorn)")
    ap.add_argument("--email", default=os.environ.get("REPTECH_DEMO_EMAIL"), required=not os.environ.get("REPTECH_DEMO_EMAIL"))
    ap.add_argument("--name", default=DEFAULT_NAME)
    ap.add_argument("--users", type=int, default=1500, help="utenti simulati (~1,6 contenuti ciascuno)")
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--reset", action="store_true", help="elimina e ricrea il progetto se esiste")
    ap.add_argument("--no-wait", action="store_true", help="non attendere la fine dell'arricchimento")
    ap.add_argument("--accept-notice", action="store_true",
                    help="accetta le condizioni d'uso mostrate nella pagina di accesso, se l'istanza le richiede")
    a = ap.parse_args(argv)
    password = os.environ.get("REPTECH_DEMO_PASSWORD") or getpass.getpass("Password: ")
    with httpx.Client(base_url=a.url.rstrip("/"), timeout=600) as c:
        body = {"email": a.email, "password": password}
        r = c.get("/login-notice")
        notice = r.json().get("notice") if r.status_code == 200 else None
        if notice and notice.get("require_accept"):
            if not a.accept_notice:
                print(f"L'istanza richiede di accettare «{notice.get('title') or 'condizioni d uso'}»: leggerle "
                      "nella pagina di accesso e rilanciare con --accept-notice.", file=sys.stderr)
                return 1
            body["notice_version"] = notice["version"]
        _ok(c.post("/auth/login", json=body), "login")
        try:
            out = seed(c, name=a.name, users=a.users, months=a.months, seed_value=a.seed, reset=a.reset,
                       wait=not a.no_wait)
        except SeedError as exc:
            print(f"ERRORE: {exc}", file=sys.stderr)
            return 1
    print(f"Pronto: progetto {out['project_id']} '{a.name}', {out['rows']} righe.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
