"""Argomenti: ripartizione dei post e delle interlocuzioni per argomento del Dizionario Tematico e
per argomenti generali, sull'insieme e sul singolo ente."""
import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-009")
TEMATICO = {"conti", "truffe", "app"}


def _coppie(voci):
    return [(v["topic"], v["count"]) for v in voci]


def _righe():
    """Dieci post di utenti verso xyz: 3 conti, 2 truffe, 1 app, 4 senza argomento; cinque sono
    interlocuzioni (2 truffe, 1 conti, 2 senza argomento). Un post dell'ente non entra nel conto."""
    return [
        riga(1, argomento="conti", interlocuzione=True), riga(2, argomento="conti"), riga(3, argomento="conti"),
        riga(4, argomento="truffe", interlocuzione=True), riga(5, argomento="truffe", interlocuzione=True),
        riga(6, argomento="app"),
        riga(7, interlocuzione=True), riga(8, interlocuzione=True), riga(9), riga(10),
        riga(11, ruolo="ente", argomento="app"),
    ]


def test_ripartizione_per_argomento_dei_post_ordinata_per_frequenza_con_i_senza_argomento_in_fondo():
    voci = ra.social(_righe(), {})["posts"]["topics"]
    assert _coppie(voci[:-1]) == [("conti", 3), ("truffe", 2), ("app", 1)]
    # i contenuti senza argomento sono i più numerosi, ma stanno in fondo
    assert voci[-1]["topic"] not in TEMATICO and voci[-1]["count"] == 4
    assert sum(v["count"] for v in voci) == 10


def test_ripartizione_per_argomento_delle_sole_interlocuzioni():
    voci = ra.social(_righe(), {})["interlocutions"]["topics"]
    assert _coppie(voci[:-1]) == [("truffe", 2), ("conti", 1)]
    assert voci[-1]["topic"] not in TEMATICO and voci[-1]["count"] == 2
    assert sum(v["count"] for v in voci) == 5


def test_argomenti_generali_per_post_e_interlocuzioni():
    """Con una run attiva ogni contenuto ha il suo argomento generale e gli indicatori ricevono
    l'anagrafica degli argomenti (etichetta e parole chiave)."""
    generali = {7: {"label": "Accesso all'app", "keywords": ["app", "accesso"], "size": 3},
                2: {"label": "Bonifici in ritardo", "keywords": ["bonifico"], "size": 2}}
    righe = [riga(1, interlocuzione=True), riga(2), riga(3), riga(4, interlocuzione=True),
             riga(5, interlocuzione=True)]
    for r, g in zip(righe, (7, 7, 7, 2, 2)):
        r.topic_general = g
    s = ra.social(righe, {}, generali)
    post, inter = s["posts"]["general_topics"], s["interlocutions"]["general_topics"]
    assert [(v["topic"], v["label"], v["count"]) for v in post] == [(7, "Accesso all'app", 3),
                                                                    (2, "Bonifici in ritardo", 2)]
    assert [(v["topic"], v["label"], v["count"]) for v in inter] == [(2, "Bonifici in ritardo", 2),
                                                                     (7, "Accesso all'app", 1)]
    assert post[0]["keywords"] == ["app", "accesso"]


def test_sul_singolo_ente_entrano_solo_i_suoi_contenuti():
    righe = [
        riga(1, argomento="conti", interlocuzione=True), riga(2, argomento="conti"), riga(3, argomento="app"),
        riga(4, ente="abc", argomento="truffe", interlocuzione=True), riga(5, ente="abc", argomento="conti"),
        riga(6, ente="abc", argomento="conti", interlocuzione=True),
    ]
    generali = {1: {"label": "Uno", "keywords": []}, 2: {"label": "Due", "keywords": []}}
    for r, g in zip(righe, (1, 1, 1, 2, 2, 1)):
        r.topic_general = g

    def di(ente):
        return ra.social([r for r in righe if r.target_entity == ente], {}, generali)

    xyz, abc = di("xyz"), di("abc")
    assert _coppie(xyz["posts"]["topics"]) == [("conti", 2), ("app", 1)]            # niente truffe: è di abc
    assert _coppie(xyz["interlocutions"]["topics"]) == [("conti", 1)]
    assert _coppie(xyz["posts"]["general_topics"]) == [(1, 3)]
    assert _coppie(xyz["interlocutions"]["general_topics"]) == [(1, 1)]
    assert _coppie(abc["posts"]["topics"]) == [("conti", 2), ("truffe", 1)]
    assert _coppie(abc["interlocutions"]["topics"]) == [("conti", 1), ("truffe", 1)]
    assert _coppie(abc["posts"]["general_topics"]) == [(2, 2), (1, 1)]
