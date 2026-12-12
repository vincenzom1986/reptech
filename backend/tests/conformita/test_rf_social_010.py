"""Score di sentiment continuo tra -1 e 1, coerente con la classe a 5 livelli.

Regole:
- il modello linguistico propone, con la classe, uno score: se è un numero tra -1 e 1 lo si usa
  (metodo «modello»);
- se un classificatore dà le probabilità delle cinque classi, lo score è il valore atteso
  Σ pₖ·vₖ con v = (-1, -0,5, 0, 0,5, 1) (metodo «valore_atteso»);
- in entrambi i casi comanda la classe: lo score è riportato nel suo intervallo e arrotondato a
  2 decimali per i post, 1 per le news;
- se lo score manca, non è un numero o è fuori da [-1, 1] vale il valore fisso della classe
  (metodo «classe»).

Intervalli (scritti qui a mano, dalla scala della gara):
  fortemente negativo [-1; -0,6]   negativo (-0,6; -0,2]   neutro (-0,2; 0,2)
  positivo [0,2; 0,6)              fortemente positivo [0,6; 1]
Un estremo escluso si allontana di un passo di arrotondamento: per «positivo» il massimo è 0,59 sui
post e 0,5 sulle news; per «neutro» sui post gli estremi sono -0,19 e 0,19, sulle news -0,1 e 0,1.
Tutti i valori attesi sono calcolati a mano."""
import json
from datetime import datetime, timezone

import pytest

from app.reptech.core.labels import resolve_score
from app.reptech.core.llm_labeler import PROMPT_VERSION, Label, LabelItem, build_messages, parse_response

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-010")
U = timezone.utc

# (minimo ammesso, massimo ammesso) per classe, scritti a mano
LIMITI_POST = {"fortemente negativo": (-1.0, -0.6), "negativo": (-0.59, -0.2), "neutro": (-0.19, 0.19),
               "positivo": (0.2, 0.59), "fortemente positivo": (0.6, 1.0)}
LIMITI_NEWS = {"fortemente negativo": (-1.0, -0.6), "negativo": (-0.5, -0.2), "neutro": (-0.1, 0.1),
               "positivo": (0.2, 0.5), "fortemente positivo": (0.6, 1.0)}
VALORE_FISSO = {"fortemente negativo": -1.0, "negativo": -0.5, "neutro": 0.0, "positivo": 0.5,
                "fortemente positivo": 1.0}


# --- la regola ------------------------------------------------------------------------------------

def test_lo_score_proposto_dal_modello_dentro_lintervallo_resta_comè():
    assert resolve_score("positivo", "post", proposed=0.34) == (0.34, "modello")


def test_lo_score_proposto_oltre_lintervallo_e_vincolato_al_massimo_della_classe():
    # «positivo» arriva fino a 0,6 escluso: 0,59 con due decimali (post), 0,5 con uno (news)
    assert resolve_score("positivo", "post", proposed=0.9) == (0.59, "modello")
    assert resolve_score("positivo", "news", proposed=0.9) == (0.5, "modello")
    # e al minimo: «negativo» parte da -0,6 escluso
    assert resolve_score("negativo", "post", proposed=-0.95) == (-0.59, "modello")
    # comanda la classe anche quando lo score è dell'altro segno
    assert resolve_score("negativo", "post", proposed=0.4) == (-0.2, "modello")


def test_news_un_decimale():
    # -0,07 con un decimale è -0,1, che sta in «neutro» per le news (estremi -0,1 e 0,1)
    assert resolve_score("neutro", "news", proposed=-0.07) == (-0.1, "modello")
    assert resolve_score("neutro", "post", proposed=-0.07) == (-0.07, "modello")
    assert resolve_score("positivo", "news", proposed=0.34) == (0.3, "modello")


@pytest.mark.parametrize("proposto", [None, "abc", 3.2, -1.5, float("nan"), float("inf"), True, [0.3], {"v": 0.3}, ""])
def test_score_assente_non_numerico_o_fuori_scala_vale_il_valore_della_classe(proposto):
    assert resolve_score("positivo", "post", proposed=proposto) == (0.5, "classe")
    assert resolve_score("fortemente negativo", "news", proposed=proposto) == (-1.0, "classe")


def test_gli_estremi_della_scala_sono_score_validi():
    assert resolve_score("fortemente positivo", "post", proposed=1) == (1.0, "modello")
    assert resolve_score("fortemente negativo", "post", proposed=-1.0) == (-1.0, "modello")
    assert resolve_score("neutro", "post", proposed=0) == (0.0, "modello")


def test_con_le_probabilita_lo_score_e_il_valore_atteso():
    # 0·(-1) + 0,1·(-0,5) + 0,2·0 + 0,6·0,5 + 0,1·1 = -0,05 + 0,30 + 0,10 = 0,35
    assert resolve_score("positivo", "post", probs=(0.0, 0.1, 0.2, 0.6, 0.1)) == (0.35, "valore_atteso")
    # news, una cifra: 0,1·(-0,5) + 0,3·0 + 0,5·0,5 + 0,1·1 = -0,05 + 0,25 + 0,10 = 0,30
    assert resolve_score("positivo", "news", probs=(0.0, 0.1, 0.3, 0.5, 0.1)) == (0.3, "valore_atteso")
    # 0,7·(-1) + 0,2·(-0,5) + 0,1·0 = -0,80
    assert resolve_score("fortemente negativo", "post", probs=(0.7, 0.2, 0.1, 0.0, 0.0)) == (-0.8, "valore_atteso")


def test_il_valore_atteso_e_vincolato_allintervallo_della_classe():
    # 0,1·0 + 0,5·0,5 + 0,4·1 = 0,65: oltre «positivo», riportato a 0,59
    assert resolve_score("positivo", "post", probs=(0.0, 0.0, 0.1, 0.5, 0.4)) == (0.59, "valore_atteso")
    # 0,45·(-0,5) + 0,1·0 + 0,45·0,5 = 0: la classe scelta è «negativo», lo score sale fino a -0,2
    assert resolve_score("negativo", "post", probs=(0.0, 0.45, 0.1, 0.45, 0.0)) == (-0.2, "valore_atteso")


def test_le_probabilita_prevalgono_sullo_score_proposto_e_se_non_valide_si_ignorano():
    assert resolve_score("positivo", "post", proposed=0.21, probs=(0.0, 0.1, 0.2, 0.6, 0.1)) == (0.35, "valore_atteso")
    for non_valide in ((0.5, 0.5), (0.2, 0.2, 0.2, 0.2, "x"), (0.9, 0.9, 0.9, 0.9, 0.9), (-0.2, 0.2, 0.4, 0.4, 0.2), ()):
        assert resolve_score("positivo", "post", proposed=0.21, probs=non_valide) == (0.21, "modello")
        assert resolve_score("positivo", "post", probs=non_valide) == (0.5, "classe")


@pytest.mark.parametrize("classe", list(VALORE_FISSO))
def test_lo_score_sta_sempre_nellintervallo_della_classe(classe):
    """Qualunque cosa proponga il modello, per tutte e cinque le classi: post con al massimo due
    decimali, news con uno."""
    for fonte, limiti in (("post", LIMITI_POST), ("news", LIMITI_NEWS)):
        minimo, massimo = limiti[classe]
        decimali = 2 if fonte == "post" else 1
        for k in range(-120, 121):                           # da -1,20 a 1,20 a passi di 0,01
            for proposto in (k / 100, k / 100 + 0.004, None):
                s, metodo = resolve_score(classe, fonte, proposed=proposto)
                assert minimo <= s <= massimo, (classe, fonte, proposto, s)
                assert round(s, decimali) == s and len(repr(abs(s)).split(".")[1]) <= decimali, (proposto, s)
                assert metodo == ("modello" if proposto is not None and -1 <= proposto <= 1 else "classe")
        assert resolve_score(classe, fonte) == (VALORE_FISSO[classe], "classe")


# --- istruzioni e risposta del modello linguistico (risposte scritte a mano, nessuna chiamata) -----

def test_le_istruzioni_chiedono_lo_score_e_spiegano_gli_intervalli():
    sistema = build_messages([("post", "testo")], [])[0]["content"]
    assert PROMPT_VERSION == "v3"
    assert '"score": ' in sistema and "SCORE" in sistema
    for frammento in ("da -1 a -0.6", "da -0.6 (escluso) a -0.2", "da -0.2 (escluso) a 0.2 (escluso)",
                      "da 0.2 a 0.6 (escluso)", "da 0.6 a 1"):
        assert frammento in sistema, frammento
    assert "due decimali" in sistema and "un decimale" in sistema


def _risposta(*oggetti):
    return json.dumps([{"i": i, "rationale": "x", "topics": [], "interlocution": False, **o}
                       for i, o in enumerate(oggetti, 1)])


def test_la_risposta_del_modello_porta_classe_e_score_nella_stessa_chiamata():
    lotto = [LabelItem(str(n), "post", "testo") for n in range(1, 8)]
    out = _risposta({"sentiment": "positivo", "score": 0.34}, {"sentiment": "positivo", "score": 0.9},
                    {"sentiment": "positivo"}, {"sentiment": "positivo", "score": "abc"},
                    {"sentiment": "positivo", "score": 3.2}, {"sentiment": "negativo", "score": "-0.45"},
                    {"sentiment": "neutro", "score": None})
    etichette = parse_response("Ecco le etichette:\n" + out, lotto, [], "llm:x@v3")
    assert [e.sentiment for e in etichette] == ["positivo"] * 5 + ["negativo", "neutro"]
    assert [e.score for e in etichette] == [0.34, 0.9, None, None, None, -0.45, None]
    assert all(e.prompt_version == "v3" and e.probs is None for e in etichette)
    # lo score non valido non fa scartare l'etichetta: resta la classe
    risolti = [resolve_score(e.sentiment, "post", proposed=e.score, probs=e.probs) for e in etichette]
    assert risolti == [(0.34, "modello"), (0.59, "modello"), (0.5, "classe"), (0.5, "classe"), (0.5, "classe"),
                       (-0.45, "modello"), (0.0, "classe")]


def test_risposta_per_una_news_un_decimale():
    out = _risposta({"sentiment": "neutro", "score": -0.07, "interlocution": None})
    (e,) = parse_response(out, [LabelItem("1", "news", "testo")], [], "llm:x@v3")
    assert resolve_score(e.sentiment, "news", proposed=e.score) == (-0.1, "modello")


# --- su database, con il classificatore finto ------------------------------------------------------

def _progetto(db, db_org_id, post):
    from app.reptech.enrich import run_entities
    from tests.reptech_helpers import add, make_project, upload
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    ids = {k: add(db, pid, ds, testo, author=f"utente_{k}", channel=canale, at=datetime(2026, 5, 4, 9, tzinfo=U), **campi)
           for k, testo, canale, campi in post}
    run_entities(db, pid)
    return pid, ids


POST = [("a", "@bancaxyz servizio discreto", "Twitter", {}), ("b", "@bancaxyz servizio ottimo davvero", "Twitter", {}),
        ("c", "@bancaxyz nulla da segnalare", "Twitter", {}),
        ("n", "Banca XYZ presenta i conti del trimestre", "News", {"title": "I conti di Banca XYZ"})]


def test_classificazione_salva_score_e_metodo_su_arricchimento_e_predizione(db, db_org_id):
    from app.models import MentionEnrichment, MentionPrediction
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    pid, ids = _progetto(db, db_org_id, POST)

    def finto(it):
        if "discreto" in it.text_masked:
            return ("positivo", (), False, 0.34)                     # score proposto dal modello
        if "ottimo" in it.text_masked:
            return ("positivo", (), False, 0.9)                      # oltre l'intervallo della classe
        if "trimestre" in it.text_masked:
            return ("neutro", (), None, -0.07)                       # news: un decimale
        return ("neutro", (), False)                                 # tre valori, come i test esistenti
    run_classification(db, pid, FakeReptechClassifier(finto))
    attesi = {"a": ("positivo", 0.34, "modello"), "b": ("positivo", 0.59, "modello"),
              "c": ("neutro", 0.0, "classe"), "n": ("neutro", -0.1, "modello")}
    for chiave, atteso in attesi.items():
        e = db.get(MentionEnrichment, ids[chiave])
        assert (e.sentiment_class, e.sentiment_score, e.sentiment_score_method) == atteso, chiave
        p = db.query(MentionPrediction).filter_by(mention_id=ids[chiave]).one()
        assert (p.sentiment_class, p.sentiment_score, p.sentiment_score_method) == atteso, chiave


def test_classificatore_con_probabilita_salva_il_valore_atteso(db, db_org_id):
    from app.models import MentionEnrichment
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    pid, ids = _progetto(db, db_org_id, POST[:1])
    # 0,1·(-0,5) + 0,1·0 + 0,7·0,5 + 0,1·1 = -0,05 + 0,35 + 0,10 = 0,40
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("positivo", (), False, None, (0.0, 0.1, 0.1, 0.7, 0.1))))
    e = db.get(MentionEnrichment, ids["a"])
    assert (e.sentiment_class, e.sentiment_score, e.sentiment_score_method) == ("positivo", 0.4, "valore_atteso")


# --- affinamento del tono: cambia la classe, lo score la segue, il metodo resta -------------------------

class _ConTono:
    """Classificatore finto che, come il modello linguistico, propone classe, score e tono."""
    backend, batch_size = "fake", 20

    def __init__(self, etichetta, version="fake@tono"):
        self.etichetta, self.version = etichetta, version

    def classify(self, items, topics, *, db=None, org_id=None):
        return [Label(it.uid, self.version, PROMPT_VERSION, **self.etichetta(it)) for it in items]


SARCASMO = [("s", "@bancaxyz complimenti davvero, tre settimane per un bonifico", "Twitter", {})]


def _sarcastico(score):
    return lambda it: {"sentiment": "positivo", "rationale": "lode", "topics": (), "interlocution": False,
                       "score": score, "tone": "sarcasmo", "tone_evidence": "complimenti davvero", "tone_confidence": 0.9}


def test_affinamento_del_tono_riporta_lo_score_nel_nuovo_intervallo_e_conserva_il_metodo(db, db_org_id):
    from app.models import MentionEnrichment, MentionPrediction
    from app.reptech.classifier import apply_tone, run_classification
    pid, ids = _progetto(db, db_org_id, SARCASMO)
    run_classification(db, pid, _ConTono(_sarcastico(0.34)))
    e = db.get(MentionEnrichment, ids["s"])
    # il sarcasmo corregge «positivo» in «negativo»: 0,34 scende al massimo di «negativo», -0,2 (non -0,5)
    assert (e.sentiment_class, e.sentiment_refined_from) == ("negativo", "positivo")
    assert (e.sentiment_score, e.sentiment_score_method) == (-0.2, "modello")
    p = db.query(MentionPrediction).filter_by(mention_id=ids["s"]).one()
    assert (p.sentiment_class, p.sentiment_score, p.sentiment_score_method) == ("negativo", -0.2, "modello")
    # il ricalcolo del tono sullo storico non cambia nulla
    assert apply_tone(db, pid) == 0
    db.refresh(e)
    assert (e.sentiment_class, e.sentiment_score, e.sentiment_score_method) == ("negativo", -0.2, "modello")


def test_affinamento_del_tono_senza_score_proposto_resta_al_valore_della_classe(db, db_org_id):
    from app.models import MentionEnrichment
    from app.reptech.classifier import run_classification
    pid, ids = _progetto(db, db_org_id, SARCASMO)
    run_classification(db, pid, _ConTono(_sarcastico(None)))
    e = db.get(MentionEnrichment, ids["s"])
    assert (e.sentiment_class, e.sentiment_score, e.sentiment_score_method) == ("negativo", -0.5, "classe")


def test_ricalcolo_del_tono_sullo_storico_mantiene_lo_score_salvato(db, db_org_id):
    """Riga già salvata «positivo» 0,34 dal modello, con tono sarcastico proposto dal modello: il
    ricalcolo del tono corregge la classe in «negativo» e riporta lo score salvato a -0,2. La stessa
    riga con metodo «classe» (score 0,5) prende il valore fisso della nuova classe, -0,5."""
    from app.models import MentionEnrichment
    from app.reptech.classifier import apply_tone
    pid, ids = _progetto(db, db_org_id, SARCASMO + [("t", "@bancaxyz bravi, complimenti davvero", "Twitter", {})])
    for chiave, score, metodo in (("s", 0.34, "modello"), ("t", 0.5, "classe")):
        e = db.get(MentionEnrichment, ids[chiave])
        e.sentiment_class, e.sentiment_score, e.sentiment_score_method = "positivo", score, metodo
        e.tone, e.tone_confidence, e.tone_evidence, e.tone_source = "sarcasmo", 0.9, ["complimenti davvero"], "llm:x"
    db.commit()
    assert apply_tone(db, pid) == 2
    s, t = db.get(MentionEnrichment, ids["s"]), db.get(MentionEnrichment, ids["t"])
    assert (s.sentiment_class, s.sentiment_refined_from, s.sentiment_score, s.sentiment_score_method) == \
        ("negativo", "positivo", -0.2, "modello")
    assert (t.sentiment_class, t.sentiment_refined_from, t.sentiment_score, t.sentiment_score_method) == \
        ("negativo", "positivo", -0.5, "classe")


def test_rabbia_porta_negativo_a_fortemente_negativo_e_lo_score_al_bordo():
    from app.reptech.classifier import _score, refine_with_tone
    lbl = Label("1", "llm:x@v3", PROMPT_VERSION, "negativo", "protesta", (), True, tone="rabbia",
                tone_evidence="vergognatevi", tone_confidence=0.9, score=-0.3)
    nuovo, tono, prima = refine_with_tone(lbl, "vergognatevi, [ENTE_TARGET] ladri", "post", "x@v3")
    assert (nuovo.sentiment, prima, tono.tone) == ("fortemente negativo", "negativo", "rabbia")
    # -0,3 riportato in [-1; -0,6]: il valore più vicino è -0,6; il metodo resta «modello»
    assert _score(nuovo, "post") == (-0.6, "modello")
    assert nuovo.score == -0.3                                       # lo score proposto non si perde


# --- lettore dei contenuti -----------------------------------------------------------------------

def test_il_lettore_dei_contenuti_riporta_il_metodo_accanto_allo_score(client, db_engine):
    from sqlalchemy.orm import sessionmaker

    from app.models import Dataset
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from tests.reptech_helpers import add, upload
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    with sessionmaker(bind=db_engine)() as db:
        ds = Dataset(project_id=pid, filename="s.csv")
        db.add(ds)
        db.commit()
        upload(db, pid)
        a = add(db, pid, ds.id, "@bancaxyz servizio discreto", author="anna")
        b = add(db, pid, ds.id, "@bancaxyz nulla da segnalare", author="bruno")
        run_entities(db, pid)
        run_classification(db, pid, FakeReptechClassifier(
            lambda it: ("positivo", (), False, 0.34) if "discreto" in it.text_masked else ("neutro", (), False)))
    voci = {v["id"]: v for v in client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "posts"}).json()}
    assert (voci[a]["sentiment_score"], voci[a]["sentiment_score_method"]) == (0.34, "modello")
    assert (voci[b]["sentiment_score"], voci[b]["sentiment_score_method"]) == (0.0, "classe")
