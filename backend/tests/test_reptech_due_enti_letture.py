"""Consumatori della lettura per coppia contenuto + ente (I4, D7, D8, D11) sul progetto «due enti»:
file degli indicatori, vista annuale, report e lettore dei contenuti (`GET …/mentions`).

Scenario (`tests/reptech_due_enti.py`): `u1` nomina Banca Alfa (principale, positivo +0.5) e Banca
Beta (negativo −0.5, interlocuzione con risposta di Beta); `u2` scrive solo ad Alfa (neutro); Alfa
pubblica un post che nomina Beta (D6: resta solo su Alfa)."""
from app.models import EntityStats
from app.reptech import analytics as ra
from app.reptech import indicators as ind
from app.reptech import reports as rp
from app.reptech.annual import annual
from tests.reptech_due_enti import progetto_due_enti


def _kv(section):
    return dict(section.kv)


def _sezione(rep, titolo):
    return next(s for s in rep.sections if s.title == titolo)


def test_file_degli_indicatori_per_coppia(db, db_org_id):
    """Riga di Beta: un post, giudizio negativo, un'interlocuzione con risposta. Riga di sistema: i post
    sono i contenuti (2), le interlocuzioni le valutazioni (1), i giudizi uno per valutazione (D8)."""
    pid, _ = progetto_due_enti(db, db_org_id)
    _, righe, info = ind.build(db, pid, "social", "2026-05")
    r = {x["ente"]: x for x in righe}
    b = r["b"]
    assert (b["post_utenti"], b["n_negativo"], b["score_medio_post"], b["giudizio_medio_post"]) == \
        (1, 1, -0.5, "negativo")
    assert (b["interlocuzioni"], b["esplicite_con_risposta"], b["interlocuzioni_con_risposta"]) == (1, 1, 1)
    a = r["a"]
    assert (a["post_utenti"], a["interlocuzioni"], a["score_medio_post"]) == (2, 0, 0.25)
    s = r[ind.SYSTEM_KEY]
    assert (s["post_utenti"], s["interlocuzioni"], s["esplicite_con_risposta"]) == (2, 1, 1)
    assert (s["n_positivo"], s["n_negativo"], s["n_neutro"], s["score_medio_post"]) == (1, 1, 1, 0.0)
    assert (s["like_totali"], s["repost_totali"], s["utenti_distinti"], s["utenti_verso_piu_enti"]) == (14, 2, 2, 1)
    assert s["post_ente"] == 2


def test_vista_annuale_per_coppia(db, db_org_id):
    """Per ente tutte le coppie (D7): Alfa 2 post, Beta 1 post e 1 interlocuzione; ottili e mediane sui
    valori per ente. Totali dell'anno: post per contenuto, interlocuzioni per valutazione (D8)."""
    pid, _ = progetto_due_enti(db, db_org_id)
    for k in ("a", "b"):
        db.add(EntityStats(project_id=pid, entity_key=k, year=2026, rapporti=100_000, reclami=10))
    db.commit()
    out = annual(db, pid, ra.ReptechFilters(), 2026)
    blk = out["by_year"]["2026"]
    e = {x["entity"]: x for x in blk["entities"]}
    assert (e["a"]["posts"], e["a"]["interlocutions"], e["b"]["posts"], e["b"]["interlocutions"]) == (2, 0, 1, 1)
    assert (e["a"]["octile"], e["b"]["octile"]) == (2, 6)
    assert blk["medians"]["interlocutions"] == {"raw": 0.5, "per_100k": 0.5}
    assert (blk["totals"]["posts"], blk["totals"]["interlocutions"]) == (2, 1)


def test_report_stessi_numeri_del_file(db, db_org_id):
    """Report annuale di Beta e report periodico: stessi numeri del file degli indicatori."""
    pid, _ = progetto_due_enti(db, db_org_id)
    rep = rp.build(db, pid, "ente", ra.ReptechFilters(), entity="b", year=2026)
    kv = _kv(_sezione(rep, "Social media e interazioni digitali"))
    assert (kv["Post degli utenti"], kv["Interlocuzioni"], kv["Interlocuzioni con risposta"]) == (1, 1, 1)
    mensile = _sezione(rep, "Andamento mensile")
    assert mensile.rows == [["2026-05", 1, 100.0, -0.5, 1, 1, 0.0, 0, 0, None, None]]
    rep = rp.build(db, pid, "periodico", ra.ReptechFilters(period="2026-05"))
    kv = _kv(_sezione(rep, "Social media e interazioni digitali"))
    assert (kv["Post degli utenti"], kv["Interlocuzioni"], kv["Interlocuzioni con risposta"]) == (2, 1, 1)
    mensile = _sezione(rep, "Andamento mensile degli indicatori")
    assert mensile.rows == [["2026-05", 2, 33.3, 0.0, 1, 1, 0.0, 0, 0, None, None]]
    per_ente = {r[0]: r for r in _sezione(rep, "Indicatori per ente").rows}
    assert (per_ente["Banca Beta"][2], per_ente["Banca Beta"][3]) == (1, 1)
    assert (per_ente["Banca Alfa"][2], per_ente["Banca Alfa"][3]) == (2, 0)


def _lettore(client, pid, **params):
    r = client.get(f"/projects/{pid}/reptech/mentions", params=params)
    assert r.status_code == 200, r.text
    return r.json(), int(r.headers["X-Total-Count"])


def test_lettore_una_voce_per_contenuto_con_le_valutazioni(client, db, db_org_id):
    """D11: una voce per contenuto con `evaluations` (prima l'ente principale); `X-Total-Count` conta i
    contenuti. I campi di primo livello restano quelli dell'ente principale."""
    pid, ids = progetto_due_enti(db, db_org_id)
    voci, n = _lettore(client, pid)
    assert n == 2 and sorted(v["id"] for v in voci) == sorted([ids["u1"], ids["u2"]])
    v = next(x for x in voci if x["id"] == ids["u1"])
    assert (v["entity"], v["sentiment_class"], v["interlocution"]) == ("a", "positivo", None)
    ev = v["evaluations"]
    assert [(x["entity_key"], x["is_primary"]) for x in ev] == [("a", True), ("b", False)]
    assert ev[0] | {"interlocution": None} == {
        "entity_key": "a", "entity_name": "Banca Alfa", "kind": "explicit", "is_primary": True,
        "sentiment_class": "positivo", "sentiment_score": 0.5, "topic_primary": None, "tone": "apprezzamento",
        "is_interlocution": False, "interlocution": None}
    assert (ev[1]["entity_name"], ev[1]["sentiment_class"], ev[1]["sentiment_score"], ev[1]["is_interlocution"]) == \
        ("Banca Beta", "negativo", -0.5, True)
    assert ev[1]["interlocution"]["response_text"] == "@anna ci scriva in DM"
    u2 = next(x for x in voci if x["id"] == ids["u2"])
    assert [x["entity_key"] for x in u2["evaluations"]] == ["a"]
    # con i post degli enti: il post di Alfa che nomina Beta resta una voce sola (D6)
    voci, n = _lettore(client, pid, kind="all")
    assert n == 4 and len(voci) == 4 and len({x["id"] for x in voci}) == 4
    pa = next(x for x in voci if x["id"] == ids["post_a"])
    assert [x["entity_key"] for x in pa["evaluations"]] == ["a"]


def test_lettore_filtri_sulle_valutazioni(client, db, db_org_id):
    """D11: un contenuto compare se almeno una valutazione corrisponde ai filtri; con il filtro per ente
    la sua scheda viene per prima."""
    pid, ids = progetto_due_enti(db, db_org_id)
    voci, n = _lettore(client, pid, entities="b")
    assert n == 1 and [v["id"] for v in voci] == [ids["u1"]]
    assert [x["entity_key"] for x in voci[0]["evaluations"]] == ["b", "a"]
    voci, n = _lettore(client, pid, sentiments="negativo")
    assert n == 1 and [v["id"] for v in voci] == [ids["u1"]]
    assert [x["entity_key"] for x in voci[0]["evaluations"]] == ["a", "b"]
    # ordine dal più negativo: il contenuto si colloca con la sua valutazione più negativa
    voci, n = _lettore(client, pid, order="sentiment")
    assert n == 2 and [v["id"] for v in voci] == [ids["u1"], ids["u2"]]


def test_lettore_paginazione_sui_contenuti(client, db, db_org_id):
    """La pagina si taglia sui contenuti distinti: nessun contenuto ripetuto o perso fra le pagine."""
    pid, ids = progetto_due_enti(db, db_org_id)
    p1, n1 = _lettore(client, pid, limit=1, offset=0)
    p2, n2 = _lettore(client, pid, limit=1, offset=1)
    p3, _ = _lettore(client, pid, limit=1, offset=2)
    assert n1 == n2 == 2 and p3 == []
    assert sorted([p1[0]["id"], p2[0]["id"]]) == sorted([ids["u1"], ids["u2"]])


def test_lettore_con_modello_solo_ente_principale(client, db, db_org_id):
    """Con il modello del registro (D10) le predizioni esistono solo per l'ente principale: una scheda."""
    from app.models import MentionPrediction
    pid, ids = progetto_due_enti(db, db_org_id)
    model = db.query(MentionPrediction.model_id).first()[0]
    voci, n = _lettore(client, pid, model=model)
    assert n == 2
    v = next(x for x in voci if x["id"] == ids["u1"])
    assert [(x["entity_key"], x["sentiment_class"]) for x in v["evaluations"]] == [("a", "positivo")]


def test_coppie_lette_solo_dal_progetto(client, db, db_org_id):
    """La lettura delle coppie filtra `mention_entity.project_id` (indice
    `ix_mention_entity_project_classified`): una coppia scritta per un altro progetto non entra."""
    from app.models import MentionEntity
    from tests.reptech_helpers import make_project
    pid, ids = progetto_due_enti(db, db_org_id)
    altro, _ = make_project(db, db_org_id)
    b = db.query(MentionEntity).filter_by(mention_id=ids["u1"], entity_key="b").one()
    b.project_id = altro
    db.commit()
    righe = ra.fetch_rows(db, pid, ra.ReptechFilters(), ra.entity_meta(db, pid))
    assert ("b" not in {r.target_entity for r in righe if r.id == ids["u1"]})
    voci, _ = _lettore(client, pid)
    v = next(x for x in voci if x["id"] == ids["u1"])
    assert [x["entity_key"] for x in v["evaluations"]] == ["a"]


# --- interlocuzione dell'ente principale: ripiego dopo un cambio di principale ---------------------

def _principale_cambiato(db, org_id):
    """Un post a @bancaxyz con risposta e interlocuzione; poi un nuovo Dizionario Enti dà l'account
    a «abc» e lo stadio degli enti cambia il principale, ma la pipeline si ferma prima delle
    interlocuzioni: resta l'interlocuzione (contenuto, «xyz»), senza coppia «xyz»."""
    from datetime import datetime, timezone

    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import add, make_project, upload
    U = timezone.utc
    pid, ds = make_project(db, org_id)
    upload(db, pid)
    m = add(db, pid, ds, "@bancaxyz conto bloccato aiuto", author="anna", external_id="P1")
    add(db, pid, ds, "@anna ci scriva in DM", author="bancaxyz", parent_external_id="P1",
        at=datetime(2026, 5, 4, 10, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("negativo", (), True)))
    run_interlocutions(db, pid)
    assert [(i.mention_id, i.entity_key) for i in db.query(Interlocution)] == [(m, "xyz")]
    upload(db, pid, {"entities": [{"id": "abc", "denominazione": "Banca ABC", "account": {"x": ["bancaxyz"]}}]},
           when=datetime(2026, 5, 1, tzinfo=U), apply_now=True)
    run_entities(db, pid)
    db.expire_all()
    return pid, m


def test_interlocuzione_del_principale_con_ripiego(client, db, db_org_id):
    pid, m = _principale_cambiato(db, db_org_id)
    inter = ra.fetch_interlocutions(db, pid, {(m, "abc")})
    assert inter[(m, "abc")].entity_key == "xyz"
    voci, _ = _lettore(client, pid)
    v = next(x for x in voci if x["id"] == m)
    assert v["entity"] == "abc" and v["interlocution"]["response_text"] == "@anna ci scriva in DM"
    assert v["evaluations"][0]["interlocution"]["response_text"] == "@anna ci scriva in DM"


def test_nessun_ripiego_se_l_interlocuzione_e_di_un_altra_coppia(client, db, db_org_id):
    """L'interlocuzione di Beta (coppia presente, non principale) non passa ad Alfa, neanche con il
    filtro per Alfa, che lascia fuori la riga di Beta."""
    pid, ids = progetto_due_enti(db, db_org_id)
    u1 = ids["u1"]
    assert set(ra.fetch_interlocutions(db, pid, {(u1, "a"), (u1, "b")})) == {(u1, "b")}
    assert ra.fetch_interlocutions(db, pid, {(u1, "a")}) == {}
    voci, _ = _lettore(client, pid, entities="a")
    v = next(x for x in voci if x["id"] == u1)
    assert v["interlocution"] is None
    assert {x["entity_key"]: x["interlocution"] is None for x in v["evaluations"]} == {"a": True, "b": False}
