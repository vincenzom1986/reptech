"""Progetto «due enti» per le prove della lettura per coppia contenuto + ente (I4, I16, D5–D8, D12).

Costruito con la pipeline reale (Dizionario Enti, stadio degli enti, classificazione con un
classificatore di prova che legge il segnaposto dell'ente, interlocuzioni):

- `u1` (anna) scrive «@banca_alfa ottima, @banca_beta non funziona»: coppia `a` positivo +0.5,
  coppia `b` negativo −0.5 e interlocuzione; Banca Beta risponde nella discussione del post;
- `u2` (bruno) scrive un post solo su Banca Alfa, neutro;
- Banca Alfa pubblica un post che nomina Banca Beta (D6: resta solo sull'ente autore);
- con `articolo=True`, un articolo che nomina entrambi gli enti (I16): `a` positivo, `b` negativo.
"""
from datetime import datetime, timezone

from app.reptech.classifier import FakeReptechClassifier, run_classification
from app.reptech.enrich import run_entities
from app.reptech.interlocutions import run_interlocutions
from tests.reptech_helpers import TEMATICO, add, make_project, upload

U = timezone.utc
ENTI_DUE = {"anno_riferimento": 2025, "entities": [
    {"id": "a", "denominazione": "Banca Alfa", "account": {"x": ["banca_alfa"]}, "classificazione": "banca"},
    {"id": "b", "denominazione": "Banca Beta", "account": {"x": ["banca_beta"]}, "classificazione": "banca"},
]}


def giudizio(it):
    """Negativo con interlocuzione se il segnaposto dell'ente della coppia è subito prima di «non
    funziona»; positivo se il testo dice «ottima»; altrimenti neutro. Score ±0.5: dentro l'intervallo
    delle classi, così la classificazione li conserva (0.6 sarebbe riportato a 0.59)."""
    t = it.text_masked
    if "[ENTE_TARGET] non funziona" in t:
        return ("negativo", (), True, -0.5)
    if "ottima" in t:
        return ("positivo", (), False, 0.5)
    return ("neutro", (), False, 0.0)


def progetto_due_enti(db, org_id, articolo: bool = False):
    """Crea e calcola il progetto; restituisce (project_id, {nome: id del contenuto})."""
    pid, ds = make_project(db, org_id)
    upload(db, pid, ENTI_DUE)
    upload(db, pid, TEMATICO, kind="tematico")
    ids = {
        "u1": add(db, pid, ds, "@banca_alfa ottima, @banca_beta non funziona", author="anna",
                  external_id="P1", likes=10, shares=2, at=datetime(2026, 5, 4, 9, tzinfo=U)),
        "risposta_b": add(db, pid, ds, "@anna ci scriva in DM", author="banca_beta", parent_external_id="P1",
                          at=datetime(2026, 5, 4, 10, tzinfo=U)),
        "u2": add(db, pid, ds, "@banca_alfa orari della filiale?", author="bruno", likes=4, shares=0,
                  at=datetime(2026, 5, 5, 9, tzinfo=U)),
        "post_a": add(db, pid, ds, "Con @banca_beta per il fintech day", author="banca_alfa",
                      at=datetime(2026, 5, 6, 9, tzinfo=U)),
    }
    if articolo:
        ids["articolo"] = add(db, pid, ds, "Banca Alfa ottima, Banca Beta non funziona", author="Il Sole",
                              channel="News", at=datetime(2026, 5, 7, 9, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(giudizio))
    run_interlocutions(db, pid)
    return pid, ids
