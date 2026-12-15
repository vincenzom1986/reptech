"""Modulo `pairs`: campi di valutazione per coppia contenuto + ente (D1, D2, D8)."""
from types import SimpleNamespace

from app.reptech.pairs import EVAL_FIELDS, copy_eval, distinct_contents, row_key


def test_eval_fields_sono_quelli_del_progetto_nell_ordine():
    assert EVAL_FIELDS == (
        "sentiment_class", "sentiment_score", "sentiment_score_method", "sentiment_rationale",
        "sentiment_refined_from", "is_interlocution", "topic_primary", "topics", "topic_evidence", "tone",
        "tone_confidence", "tone_evidence", "tone_source", "model_versions", "classified_at",
    )
    assert isinstance(EVAL_FIELDS, tuple) and len(EVAL_FIELDS) == 15


def test_copy_eval_copia_tutti_i_campi_anche_vuoti_e_nient_altro():
    src = SimpleNamespace(**{f: f"v_{f}" for f in EVAL_FIELDS}, entity_key="a", mention_id=1)
    src.sentiment_score = None                                           # anche i vuoti si copiano
    dst = SimpleNamespace(**{f: "vecchio" for f in EVAL_FIELDS}, entity_key="b", mention_id=2)
    copy_eval(src, dst)
    assert {f: getattr(dst, f) for f in EVAL_FIELDS} == {f: getattr(src, f) for f in EVAL_FIELDS}
    assert dst.sentiment_score is None
    assert (dst.entity_key, dst.mention_id) == ("b", 2)                  # gli altri campi restano


def test_row_key_e_contenuto_piu_ente():
    assert row_key(SimpleNamespace(id=7, target_entity="a", is_primary=True)) == (7, "a")


def test_distinct_contents_una_riga_per_contenuto_con_quella_principale():
    secondaria = SimpleNamespace(id=1, target_entity="b", is_primary=False)
    principale = SimpleNamespace(id=1, target_entity="a", is_primary=True)
    altra = SimpleNamespace(id=2, target_entity="c", is_primary=True)
    righe = distinct_contents([secondaria, principale, altra])
    assert len(righe) == 2
    assert righe[0] is principale                                        # ordine: prima comparsa dell'id
    assert righe[1] is altra


def test_distinct_contents_senza_principale_tiene_la_prima():
    prima = SimpleNamespace(id=3, target_entity="b", is_primary=False)
    seconda = SimpleNamespace(id=3, target_entity="c", is_primary=False)
    assert distinct_contents([prima, seconda]) == [prima]
