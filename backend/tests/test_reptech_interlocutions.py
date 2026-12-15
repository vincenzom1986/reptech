from datetime import datetime, timedelta

from app.reptech.interlocutions import extract_mentions, find_reiterations, match_responses

T0 = datetime(2026, 5, 4, 9, 0)


def il(i, author="anna", entity="xyz", ext=None, thread=None, channel="Twitter", at=T0, topic="conti"):
    return {"id": i, "external_id": ext, "thread_id": thread, "entity_key": entity, "author": author,
            "channel": channel, "published_at": at, "topic": topic}


def ep(i, entity="xyz", parent=None, thread=None, channel="Twitter", at=T0 + timedelta(hours=2), mentions=("anna",)):
    return {"id": i, "entity_key": entity, "parent_external_id": parent, "thread_id": thread, "channel": channel,
            "published_at": at, "mentions": set(mentions)}


def test_earliest_valid_candidate_wins_whatever_the_method():
    # decisione Q16: la prima risposta è la prima nel tempo tra i candidati validi
    ils = [il(1, ext="E1")]
    posts = [ep(10, at=T0 + timedelta(minutes=30)),                          # euristica più vicina
             ep(11, parent="E1", at=T0 + timedelta(hours=5), mentions=())]    # metadati
    assert match_responses(ils, posts) == {1: (10, "heuristic")}
    assert match_responses(ils, posts[1:]) == {1: (11, "metadata")}


def test_thread_needs_author_mention():
    ils = [il(1, thread="T1")]
    far = T0 + timedelta(days=8)                         # oltre la finestra: può valere solo il thread
    assert match_responses(ils, [ep(10, thread="T1", mentions=("bruno",), at=far)]) == {}
    assert match_responses(ils, [ep(10, thread="T1", mentions=("anna",), at=far)]) == {1: (10, "metadata")}
    # l'utente è fonte + account: «@anna» su un'altra fonte non è l'autore dell'interlocuzione
    assert match_responses(ils, [ep(10, thread="T1", mentions=("anna",), channel="Facebook")]) == {}


def test_heuristic_window_order_channel_entity():
    ils = [il(1)]
    assert match_responses(ils, [ep(10)]) == {1: (10, "heuristic")}
    assert match_responses(ils, [ep(10, at=T0 + timedelta(days=7, minutes=1))]) == {}        # fuori finestra
    assert match_responses(ils, [ep(10, at=T0 - timedelta(minutes=5))]) == {}                  # prima del post
    assert match_responses(ils, [ep(10, channel="Facebook")]) == {}                             # altro canale
    assert match_responses(ils, [ep(10, entity="abc")]) == {}                                   # altro ente
    assert match_responses(ils, [ep(10, mentions=("bruno",))]) == {}                            # non cita l'utente


def test_one_response_per_interlocution_nearest_pairs():
    ils = [il(1, at=T0), il(2, at=T0 + timedelta(hours=3))]
    posts = [ep(10, at=T0 + timedelta(hours=4))]
    # la stessa risposta vale per entrambe le interlocuzioni precedenti dell'utente (RF-SOCIAL-OBB-015)
    assert match_responses(ils, posts) == {1: (10, "heuristic"), 2: (10, "heuristic")}
    posts.append(ep(11, at=T0 + timedelta(hours=1)))
    assert match_responses(ils, posts) == {1: (11, "heuristic"), 2: (10, "heuristic")}


def test_case_insensitive_channel_and_handles():
    assert match_responses([il(1, author="anna", channel="twitter")],
                           [ep(10, channel="Twitter", mentions=("anna",))]) == {1: (10, "heuristic")}


def test_reiterations_chain_and_rules():
    ils = [il(1, at=T0), il(2, at=T0 + timedelta(days=6)), il(3, at=T0 + timedelta(days=12)),
           il(4, at=T0 + timedelta(days=30)),
           il(5, at=T0 + timedelta(days=1), topic="truffe"),            # altro argomento
           il(6, at=T0 + timedelta(days=2), entity="abc"),               # altro ente
           il(7, at=T0 + timedelta(days=2), author="bruno")]             # altro utente
    assert find_reiterations(ils, same_topic=True) == {2: 1, 3: 2}
    assert find_reiterations(ils) == {5: 1, 2: 5, 3: 2}                  # l'argomento non conta


def test_extract_mentions():
    assert extract_mentions("@Anna_R grazie, @bruno.b ti scriviamo. mail: x@y.it") == {"anna_r", "bruno.b"}


def test_run_stages_end_to_end(db, db_org_id):
    from datetime import timezone
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    q1 = add(db, pid, ds, "@bancaxyz conto bloccato, aiuto", author="anna", external_id="A1",
             at=datetime(2026, 5, 4, 9, tzinfo=U))
    add(db, pid, ds, "@anna ci scriva in DM", author="bancaxyz", parent_external_id="A1",
        at=datetime(2026, 5, 4, 10, 30, tzinfo=U))
    q2 = add(db, pid, ds, "Banca ABC conto bloccato da giorni", author="bruno", at=datetime(2026, 5, 5, 9, tzinfo=U))
    add(db, pid, ds, "@bruno ci dispiace, verifichiamo", author="banca_abc", at=datetime(2026, 5, 6, 9, tzinfo=U))
    q3 = add(db, pid, ds, "@bancaxyz ancora conto bloccato!", author="anna", at=datetime(2026, 5, 8, 9, tzinfo=U))
    add(db, pid, ds, "Banca XYZ ha un'app bellissima", author="carla", at=datetime(2026, 5, 8, 10, tzinfo=U))

    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "bloccato" in it.text_masked else ("positivo", (), False)))
    assert run_interlocutions(db, pid) == 3
    rows = {r.mention_id: r for r in db.query(Interlocution)}
    assert (rows[q1].match_method, rows[q1].response_minutes, rows[q1].kind) == ("metadata", 90.0, "explicit")
    assert (rows[q2].match_method, rows[q2].response_minutes, rows[q2].kind) == ("heuristic", 1440.0, "implicit")
    assert rows[q3].match_method == "none" and rows[q3].reiteration_of == rows[q1].id
    # esito: q1 passata in DM e poi riaperta (reiterazione) → negativo; q2 senza seguito → non determinato
    assert (rows[q1].outcome, rows[q1].private_handoff, rows[q1].outcome_mention_id) == ("negativo", True, q3)
    assert (rows[q2].outcome, rows[q2].private_handoff, rows[q2].resolution_minutes) == ("non_determinato", False, None)
    assert rows[q3].outcome is None
    assert run_interlocutions(db, pid) == 3 and db.query(Interlocution).count() == 3     # idempotente


# --- esito (RF-WEB-DASH-SOC-OBB-009) ------------------------------------------------------

def test_outcome_rules():
    from app.reptech.core.outcome import entity_signal, is_private_handoff, user_signal
    assert user_signal("@bancaxyz grazie, tutto risolto!", None) == "positivo"
    assert user_signal("non è stato ancora risolto niente", "neutro") == "negativo"   # negazione prima
    assert user_signal("ancora nulla, vergogna", "positivo") == "negativo"
    assert user_signal("ok", "neutro") is None
    assert user_signal("ok", "negativo") == "negativo" and user_signal("ok", "positivo") == "positivo"
    assert entity_signal("Siamo lieti che il problema sia stato risolto") == "positivo"
    assert entity_signal("Grazie per la segnalazione, verifichiamo") is None           # cortesia, non esito
    assert entity_signal("Ci risulta non ancora risolto, la ricontattiamo") is None
    assert is_private_handoff("@anna ci scriva in DM") and is_private_handoff("ci invii un messaggio privato")
    assert not is_private_handoff("@anna verifichiamo subito")


def up(i, author="anna", at=T0 + timedelta(hours=5), text="grazie, risolto", sentiment=None, parent=None,
       thread=None, entity="xyz", channel="Twitter", ext=None):
    return {"id": i, "author": author, "published_at": at, "text": text, "sentiment_class": sentiment,
            "parent_external_id": parent, "thread_id": thread, "target_entity": entity, "channel": channel,
            "external_id": ext}


def _resp(text="@anna verifichiamo", **kw):
    p = ep(10, **kw)
    p.update(text=text, external_id="R10")
    return p


def test_detect_outcomes_positive_negative_private_unknown():
    from app.reptech.interlocutions import detect_outcomes
    ils, resp = [il(1, ext="E1")], {1: (10, "metadata")}
    o = detect_outcomes(ils, resp, [_resp()], [up(20, parent="R10")], {})
    assert o[1]["outcome"] == "positivo" and o[1]["mention_id"] == 20 and o[1]["at"] == T0 + timedelta(hours=5)
    o = detect_outcomes(ils, resp, [_resp()], [up(20, text="non funziona ancora niente")], {})
    assert o[1]["outcome"] == "negativo"
    # nessun seguito: in privato se la risposta sposta in DM, altrimenti non determinato
    assert detect_outcomes(ils, resp, [_resp("@anna ci scriva in DM")], [], {})[1]["outcome"] == "in_privato"
    assert detect_outcomes(ils, resp, [_resp()], [], {})[1]["outcome"] == "non_determinato"
    # nessuna risposta: l'esito si cerca nei 14 giorni dopo l'interlocuzione; senza segnali resta senza esito
    assert detect_outcomes(ils, {}, [_resp()], [up(20)], {})[1]["outcome"] == "positivo"
    assert detect_outcomes(ils, {}, [_resp()], [], {}) == {}


def test_detect_outcomes_linking_and_window():
    from app.reptech.interlocutions import detect_outcomes
    ils, resp = [il(1, ext="E1")], {1: (10, "metadata")}
    eps = [_resp()]
    # post prima della risposta, fuori finestra, di altro utente o non collegato: ignorati
    assert detect_outcomes(ils, resp, eps, [up(20, at=T0 + timedelta(hours=1))], {})[1]["outcome"] == "non_determinato"
    assert detect_outcomes(ils, resp, eps, [up(20, at=T0 + timedelta(days=15))], {})[1]["outcome"] == "non_determinato"
    assert detect_outcomes(ils, resp, eps, [up(20, author="bruno")], {})[1]["outcome"] == "non_determinato"
    assert detect_outcomes(ils, resp, eps, [up(20, entity="abc", channel="Facebook")], {})[1]["outcome"] == "non_determinato"
    # stesso ente e canale (euristica) o stesso thread: collegati
    assert detect_outcomes(ils, resp, eps, [up(20)], {})[1]["outcome"] == "positivo"
    assert detect_outcomes([il(1, thread="T")], resp, eps, [up(20, thread="T", entity="abc")],
                           {})[1]["outcome"] == "positivo"
    # l'utente è fonte + account: lo stesso nome su un'altra fonte non è collegato, nemmeno per thread
    assert detect_outcomes([il(1, thread="T")], resp, eps, [up(20, thread="T", entity="abc", channel="X")],
                           {})[1]["outcome"] == "non_determinato"
    # la reiterazione conta come esito negativo anche con testo neutro
    assert detect_outcomes(ils, resp, eps, [up(20, text="conto", sentiment="neutro")], {20: 1})[1]["outcome"] == "negativo"
    # vince il primo segnale decisivo (i neutri si saltano)
    ups = [up(20, text="ok", at=T0 + timedelta(hours=3)), up(21, text="ancora nulla", at=T0 + timedelta(hours=4)),
           up(22, at=T0 + timedelta(hours=6))]
    assert detect_outcomes(ils, resp, eps, ups, {})[1]["mention_id"] == 21


def test_detect_outcomes_entity_confirmation():
    from app.reptech.interlocutions import detect_outcomes
    ils, resp = [il(1, ext="E1")], {1: (10, "metadata")}
    confirm = ep(11, at=T0 + timedelta(days=1))
    confirm.update(text="@anna siamo lieti che sia tutto risolto", external_id=None)
    o = detect_outcomes(ils, resp, [_resp("@anna ci scriva in DM"), confirm], [], {})
    assert (o[1]["outcome"], o[1]["mention_id"], o[1]["private_handoff"]) == ("positivo", 11, True)
    other = dict(confirm, entity_key="abc")
    assert detect_outcomes(ils, resp, [_resp(), other], [], {})[1]["outcome"] == "non_determinato"


# --- interlocuzioni per coppia contenuto + ente (I4, D3, D5, D9) ---------------------------------

def _bloccato(it):
    """Interlocuzione negativa se il testo parla di conto bloccato, altrimenti positivo e non interlocuzione."""
    return ("negativo", (), True) if "bloccato" in it.text_masked else ("positivo", (), False)


def _due_enti(db, org_id):
    """Anna scrive a @bancaxyz e @banca_abc; risponde solo Banca ABC, nella discussione del post."""
    from datetime import timezone
    from app.reptech.enrich import run_entities
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    q = add(db, pid, ds, "@bancaxyz @banca_abc conto bloccato", author="anna", external_id="A1",
            at=datetime(2026, 5, 4, 9, tzinfo=U))
    r = add(db, pid, ds, "@anna verifichiamo", author="banca_abc", parent_external_id="A1",
            at=datetime(2026, 5, 4, 10, tzinfo=U))
    run_entities(db, pid)
    return pid, ds, q, r


def test_one_interlocution_per_pair(db, db_org_id):
    """D3: due enti interpellati nello stesso post → due interlocuzioni; la risposta vale per il suo ente."""
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.interlocutions import run_interlocutions

    pid, _, q, r = _due_enti(db, db_org_id)
    run_classification(db, pid, FakeReptechClassifier(_bloccato))
    assert run_interlocutions(db, pid) == 2
    rows = {x.entity_key: x for x in db.query(Interlocution)}
    assert set(rows) == {"xyz", "abc"} and {x.mention_id for x in rows.values()} == {q}
    assert (rows["abc"].response_mention_id, rows["abc"].match_method) == (r, "metadata")
    assert (rows["xyz"].response_mention_id, rows["xyz"].match_method) == (None, "none")
    assert run_interlocutions(db, pid) == 2 and db.query(Interlocution).count() == 2     # idempotente


def test_outcome_from_later_post_naming_the_entity(db, db_org_id):
    """D9: il post successivo che nomina solo Banca ABC dà l'esito all'interlocuzione verso ABC, con il
    giudizio della sua coppia; l'interlocuzione verso XYZ non è collegata da quel post."""
    from datetime import timezone
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import add

    pid, ds, q, _ = _due_enti(db, db_org_id)
    later = add(db, pid, ds, "@banca_abc ok", author="anna", at=datetime(2026, 5, 5, 9, tzinfo=timezone.utc))
    from app.reptech.enrich import run_entities
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(_bloccato))
    run_interlocutions(db, pid)
    rows = {x.entity_key: x for x in db.query(Interlocution)}
    assert (rows["abc"].outcome, rows["abc"].outcome_mention_id) == ("positivo", later)
    assert rows["xyz"].outcome is None and rows["xyz"].outcome_mention_id is None


def test_unevaluated_pair_is_not_an_interlocution(db, db_org_id):
    """D5: una coppia non valutata non genera interlocuzioni."""
    from app.models import Interlocution, MentionEntity
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.interlocutions import run_interlocutions
    from app.reptech.pairs import EVAL_FIELDS

    pid, _, q, _ = _due_enti(db, db_org_id)
    run_classification(db, pid, FakeReptechClassifier(_bloccato))
    b = db.query(MentionEntity).filter_by(mention_id=q, entity_key="abc").one()
    for f in EVAL_FIELDS:
        setattr(b, f, None)
    db.commit()
    assert run_interlocutions(db, pid) == 1
    assert [(x.mention_id, x.entity_key) for x in db.query(Interlocution)] == [(q, "xyz")]


def test_content_judgment_used_when_primary_pair_not_evaluated(db, db_org_id):
    """Dati scritti solo sul contenuto (prima della valutazione per coppia): l'interlocuzione verso
    l'ente principale nasce dal contenuto, una sola volta."""
    from app.models import Interlocution, MentionEntity, MentionEnrichment
    from app.reptech.interlocutions import run_interlocutions

    pid, _, q, _ = _due_enti(db, db_org_id)
    e = db.get(MentionEnrichment, q)
    e.is_interlocution, e.topic_primary = True, "conti"
    db.commit()
    assert db.query(MentionEntity).filter(MentionEntity.classified_at.isnot(None)).count() == 0
    assert run_interlocutions(db, pid) == 1
    assert [(x.mention_id, x.entity_key) for x in db.query(Interlocution)] == [(q, "xyz")]


def test_detect_outcomes_links_by_named_entity_and_pair_judgment():
    """D9 sulla funzione: il post successivo nomina XYZ (principale, negativo) e ABC (positivo)."""
    from app.reptech.interlocutions import detect_outcomes
    a = dict(il((1, "xyz"), entity="xyz"), mention_id=1)
    b = dict(il((1, "abc"), entity="abc"), mention_id=1)
    later = up(20, text="ok", sentiment="negativo", entity="xyz")
    later["entities"] = {"xyz": "negativo", "abc": "positivo"}
    o = detect_outcomes([a, b], {}, [], [later], {})
    assert (o[(1, "xyz")]["outcome"], o[(1, "abc")]["outcome"]) == ("negativo", "positivo")
    # coppia senza giudizio: vale il giudizio del contenuto
    later["entities"] = {"xyz": "negativo", "abc": None}
    assert detect_outcomes([b], {}, [], [later], {})[(1, "abc")]["outcome"] == "negativo"
    # il post non nomina ABC: nessun collegamento per «stesso ente, stesso canale»
    later["entities"] = {"xyz": "negativo"}
    assert detect_outcomes([b], {}, [], [later], {}) == {}
    # il post stesso non è un seguito della propria interlocuzione, nemmeno per l'altro ente
    same = up(1, text="ok", sentiment="positivo", entity="xyz")
    same["entities"] = {"xyz": "positivo", "abc": "positivo"}
    assert detect_outcomes([b], {}, [], [same], {}) == {}


def test_detect_outcomes_topic_of_the_pair():
    """Il post successivo è a sua volta un'interlocuzione verso ABC su un altro argomento: non è
    collegato per «stesso ente, stesso canale», anche se verso XYZ ha lo stesso argomento."""
    from app.reptech.interlocutions import detect_outcomes
    b = dict(il((1, "abc"), entity="abc", topic="conti"), mention_id=1)
    later = up(20, text="ancora nulla", entity="xyz")
    later["entities"] = {"xyz": "negativo", "abc": "negativo"}
    assert detect_outcomes([b], {}, [], [later], {},
                           interlocution_topics={(20, "abc"): "app", (20, "xyz"): "conti"}) == {}
    assert detect_outcomes([b], {}, [], [later], {},
                           interlocution_topics={(20, "abc"): "conti"})[(1, "abc")]["outcome"] == "negativo"
