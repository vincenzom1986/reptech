"""Scelta delle parole chiave per co-occorrenza (task 3): funzione pura, senza modelli."""
from app.reptech.core.rdi import topic_modeling as TM

DOCS = (["mutuo tasso rata banca"] * 6 + ["mutuo tasso surroga"] * 4 + ["carta clonata rimborso banca"] * 6
        + ["carta bloccata rimborso"] * 4 + ["filiale chiusa"] * 2)


def test_cooccurrence_prefers_words_that_appear_together():
    cands = {0: ["mutuo", "filiale", "tasso", "chiusa", "rata", "surroga"]}
    out = TM.cooccurrence_words(cands, DOCS, k=4)
    assert out[0][0] == "mutuo"                       # si parte dal termine più rilevante
    assert set(out[0]) == {"mutuo", "tasso", "rata", "surroga"}   # «filiale» e «chiusa» non compaiono col mutuo


def test_cooccurrence_adds_nothing_and_has_no_duplicates():
    cands = {0: ["mutuo", "tasso", "mutuo", "rata"], 1: ["carta", "rimborso", "clonata", "bloccata"]}
    out = TM.cooccurrence_words(cands, DOCS, k=10)
    for t, ws in out.items():
        assert len(ws) == len(set(ws))
        assert set(ws) <= set(cands[t])
    assert len(out[0]) == 3 and len(out[1]) == 4      # meno di 10 candidati: restano tutti, senza aggiunte


def test_cooccurrence_penalises_words_already_used_by_another_topic():
    cands = {0: ["mutuo", "banca", "tasso", "rata"], 1: ["carta", "banca", "rimborso", "clonata", "bloccata"]}
    out = TM.cooccurrence_words(cands, DOCS, k=3)
    assert "banca" not in out[1]                      # già del topic 0: a parità si sceglie altro
    free = TM.cooccurrence_words({1: cands[1]}, DOCS, k=5)
    assert "banca" in free[1]                         # da sola resta disponibile


def test_cooccurrence_is_deterministic_and_keeps_unknown_candidates_last():
    cands = {0: ["mutuo", "parolamaivista", "tasso", "rata"]}
    a = TM.cooccurrence_words(cands, DOCS, k=4)
    assert a == TM.cooccurrence_words(cands, DOCS, k=4)
    assert a[0][-1] == "parolamaivista"               # mai insieme alle altre: entra per ultima
    assert TM.cooccurrence_words({0: []}, DOCS) == {0: []}


def test_new_representations_are_declared():
    for kind in ("bm25", "cooc"):
        assert kind in TM.REPRESENTATIONS and TM.REPRESENTATION_RULE[kind]
    assert TM.REPRESENTATIONS[0] == "ctfidf"
