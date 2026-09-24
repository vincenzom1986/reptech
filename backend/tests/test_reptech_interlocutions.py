from datetime import datetime, timedelta

from app.reptech.interlocutions import extract_mentions, find_reiterations, match_responses

T0 = datetime(2026, 5, 4, 9, 0)


def il(i, author="anna", entity="xyz", ext=None, thread=None, channel="Twitter", at=T0, topic="conti"):
    return {"id": i, "external_id": ext, "thread_id": thread, "entity_key": entity, "author": author,
            "channel": channel, "published_at": at, "topic": topic}


def ep(i, entity="xyz", parent=None, thread=None, channel="Twitter", at=T0 + timedelta(hours=2), mentions=("anna",)):
    return {"id": i, "entity_key": entity, "parent_external_id": parent, "thread_id": thread, "channel": channel,
            "published_at": at, "mentions": set(mentions)}


def test_metadata_parent_wins_over_heuristic():
    ils = [il(1, ext="E1")]
    posts = [ep(10, at=T0 + timedelta(minutes=30)),                          # euristica più vicina
             ep(11, parent="E1", at=T0 + timedelta(hours=5), mentions=())]    # metadati
    assert match_responses(ils, posts) == {1: (11, "metadata")}


def test_thread_needs_author_mention():
    ils = [il(1, thread="T1")]
    assert match_responses(ils, [ep(10, thread="T1", mentions=("bruno",), channel="Facebook")]) == {}
    assert match_responses(ils, [ep(10, thread="T1", mentions=("anna",), channel="Facebook")]) == {1: (10, "metadata")}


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
    assert match_responses(ils, posts) == {2: (10, "heuristic")}          # la più vicina, una sola volta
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
    assert find_reiterations(ils) == {2: 1, 3: 2}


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
    assert run_interlocutions(db, pid) == 3 and db.query(Interlocution).count() == 3     # idempotente
