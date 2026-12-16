"""Controlli in più sul motore scelto: dettaglio per etichetta e per topic, stima prudente, stabilità, uso dei macro-topic."""
import pytest

from app.reptech.core.rdi import local as L
from app.reptech.core.rdi import methodology as M
from app.reptech.core.rdi.llm import LLMEngine, macro_usage, topic_system
from app.reptech.core.rdi.metrics import per_topic_metrics, sentiment_metrics
from app.reptech.core.rdi.taxonomy import TaxNode, Taxonomy

TAX = Taxonomy([TaxNode("Servizio"), TaxNode("App", parent="Servizio"), TaxNode("Sportelli", parent="Servizio"),
                TaxNode("Finanziamenti"), TaxNode("Mutui", parent="Finanziamenti", propagate=True)])


def test_per_topic_counts_missed_and_extra_worst_first():
    rows = per_topic_metrics([["App"], ["App", "Mutui"], []], [["App"], ["Mutui"], ["Mutui"]], ["App", "Mutui", "Servizio"])
    assert [r["topic"] for r in rows] == ["App", "Mutui"]          # «Servizio» non compare mai: niente riga
    app = rows[0]
    assert (app["supporto"], app["trovati"], app["mancati"], app["in_piu"]) == (2, 1, 1, 0)
    assert app["precision"] == 100 and app["recall"] == 50


def test_macro_usage_comes_from_training_and_skips_propagating_topics():
    rare = [["App"]] * 9 + [["App", "Servizio"]] + [["Servizio"]] * 3 + [["Mutui", "Finanziamenti"]] * 9
    text = macro_usage(rare, TAX)
    assert len(text) == 1 and "su 10 post" in text[0] and "anche lui in 1" in text[0] and "in 3 post" in text[0]
    assert "non aggiungere «Servizio»" in text[0]
    often = macro_usage([["App", "Servizio"]] * 9 + [["App"]], TAX)
    assert "di norma assegna anche «Servizio»" in often[0]
    assert macro_usage([["App", "Servizio"], ["App"]] * 5, TAX) == []   # nessuna tendenza chiara: nessuna regola
    assert macro_usage([["App"]] * 3, TAX) == []                        # troppo pochi esempi
    assert "USO DEI MACRO-TOPIC" not in topic_system(TAX) and text[0] in topic_system(TAX, text)


def _cand(name, oof):
    return L.Candidate(name=name, params={}, cv={}, points=0, test_pred=[], oof_pred=oof)


def test_nested_estimate_is_not_fooled_by_many_random_candidates():
    """Fra tanti candidati a caso il migliore sembra buono per fortuna: la stima prudente resta vicina al caso."""
    import random
    labels, gaps = ["positivo", "negativo", "neutro"], []
    for seed in range(8):
        rnd = random.Random(seed)
        gold = [rnd.choice(labels) for _ in range(100)]
        cands = [_cand(str(i), [rnd.choice(labels) for _ in gold]) for i in range(40)]
        best = max(sentiment_metrics(gold, c.oof_pred)["macro_f1"] for c in cands)
        est = L.nested_estimate(cands, gold, sentiment_metrics, lambda m: 0, lambda m: m["macro_f1"])
        gaps.append(best - est["macro_f1"])
    assert min(gaps) >= -0.01 and sum(gaps) / len(gaps) > 2
    perfect = L.nested_estimate([_cand("ok", list(gold))], gold, sentiment_metrics, L.sentiment_points,
                                lambda m: m["macro_f1"])
    assert perfect["macro_f1"] == 100
    assert L.nested_estimate([], gold, sentiment_metrics, L.sentiment_points, lambda m: 0) is None


def test_llm_info_does_not_claim_a_temperature_that_is_not_sent():
    sent = LLMEngine("a/b", lambda m: "").info
    assert sent["temperatura"] == 0
    info = LLMEngine("a/b", lambda m: "", temperature=None, reasoning_effort="none").info
    assert info["temperatura"] == "non inviata" and info["livello_di_ragionamento"] == "none"
    assert "non viene inviato" in M._sampling_note(info) and "Temperatura 0" not in M._LLM["sentiment"] + M._LLM["topic"]


def test_methodology_shows_confusion_topics_and_stability():
    m = sentiment_metrics(["negativo", "neutro", "neutro"], ["negativo", "negativo", "neutro"])
    txt = M._sentiment_detail({"dettaglio": {"per_classe": m["per_classe"], "confusione": m["confusione"]}})
    assert "| neutro | 0 | 1 | 1 | 50,00 | 100,00 |" in txt
    rows = per_topic_metrics([["App"]], [["App"]], ["App"])
    assert "Con meno di 5 post la misura dice poco: App." in M._topic_detail({"dettaglio": {"per_topic": rows}})
    st = {"stabilita": {"scelto": {"topic": 12, "outlier": 9, "punti": 8.5},
                        "prove": [{"seed": 43, "topic": 15, "outlier": 7, "punti": 8.5, "ari": 0.8}]}}
    assert "| seed 43 | 15 | 7 | 8,50 | 0,80 |" in M._stability_text(st)
    assert M._sentiment_detail({}) == M._topic_detail({}) == M._stability_text({}) == ""    # giri vecchi


def test_stability_of_nmf_says_there_is_nothing_to_check():
    pytest.importorskip("sklearn")
    from app.reptech.core.rdi.topic_modeling import fit_nmf, stability
    docs = ["mutuo rata tasso banca", "carta bloccata assistenza", "mutuo tasso fisso", "carta clonata assistenza"] * 10
    assert "nota" in stability(docs, None, fit_nmf(docs, k=2))
