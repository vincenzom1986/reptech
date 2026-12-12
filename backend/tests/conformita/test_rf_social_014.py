"""Indicatori sui post pubblicati dall'ente."""
import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import interloc, riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-014")


def test_post_dellente_verso_utenti_risposte_a_privati_repost_e_citazioni():
    righe = [riga(1, privato=True, interlocuzione=True),
             riga(10, ruolo="ente"),                                   # comunicazione generale
             riga(11, ruolo="ente", padre="E1"),                       # risposta a un post
             riga(12, ruolo="ente", cita_utente=True),                 # cita un utente
             riga(13, ruolo="ente", e_repost=True),                    # repost
             riga(14, ruolo="ente")]                                   # risposta abbinata al post 1
    e = ra.social(righe, {1: interloc(1, risposta=14, minuti=10.0)})["entity_posts"]
    assert e["total"] == 5
    assert (e["to_users"], e["to_users_pct"]) == (3, 60.0)            # 11, 12, 14
    assert e["replies_to_private"] == 1                               # 14
    assert (e["no_repost"], e["reposts"]) == (4, 1)
    assert e["citing_users"] == 1
