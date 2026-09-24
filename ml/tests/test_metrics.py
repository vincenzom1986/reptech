import math

import pytest

from reptech_ml.eval.metrics import (
    NONE_TOPIC,
    bootstrap_ci,
    coherence_cv,
    coherence_npmi,
    coherence_umass,
    macro_f1,
    negative_precision_recall,
    to_percent_coherence,
    topic_diversity,
    topic_rates,
)

FN, N, NE, P, FP = "fortemente negativo", "negativo", "neutro", "positivo", "fortemente positivo"


# --- sentiment -----------------------------------------------------------------------------

def test_negative_precision_recall_aggregates_fn_and_n():
    y_true = [FN, N, N, NE, NE, P, FP, N, NE, P]
    y_pred = [N, FN, NE, N, NE, P, FP, N, NE, NE]
    # pred ∈ {FN,N}: idx 0,1,3,7 → corretti (true ∈ {FN,N}) idx 0,1,7 → precision 3/4
    # true ∈ {FN,N}: idx 0,1,2,7 → ritrovati 0,1,7 → recall 3/4
    p, r = negative_precision_recall(y_true, y_pred)
    assert p == pytest.approx(75.0)
    assert r == pytest.approx(75.0)


def test_negative_precision_recall_accepts_synonyms_and_empty_pred():
    p, r = negative_precision_recall(["molto negativo", "positivo"], ["neutrale", "positivo"])
    assert (p, r) == (0.0, 0.0)


def test_lengths_must_match():
    with pytest.raises(ValueError):
        negative_precision_recall([N], [N, N])


def test_macro_f1_hand_computed():
    y_true = [N, N, NE, NE, P, P]
    y_pred = [N, NE, NE, NE, P, N]
    # N: tp1 fp1 fn1 → f1 .5 ; NE: tp2 fp1 fn0 → p 2/3 r 1 → .8 ; P: tp1 fp0 fn1 → p1 r.5 → 2/3
    assert macro_f1(y_true, y_pred) == pytest.approx((0.5 + 0.8 + 2 / 3) / 3 * 100)
    # pesata per supporto (2,2,2) = uguale alla macro
    assert macro_f1(y_true, y_pred, weighted=True) == pytest.approx((0.5 + 0.8 + 2 / 3) / 3 * 100)


def test_macro_f1_includes_predicted_only_classes():
    # FP predetta ma mai vera → F1 0 che abbassa la macro
    assert macro_f1([N, N], [N, FP]) == pytest.approx((2 / 3 + 0) / 2 * 100)


def test_macro_f1_perfect():
    assert macro_f1([FN, N, NE, P, FP], [FN, N, NE, P, FP]) == pytest.approx(100.0)


def test_macro_f1_matches_sklearn_if_available():
    sk = pytest.importorskip("sklearn.metrics")
    y_true = [FN, N, NE, NE, P, FP, N, NE, P, FN, N]
    y_pred = [N, N, NE, P, P, FP, FN, NE, NE, FN, N]
    assert macro_f1(y_true, y_pred) == pytest.approx(100 * sk.f1_score(y_true, y_pred, average="macro"))
    assert macro_f1(y_true, y_pred, weighted=True) == pytest.approx(
        100 * sk.f1_score(y_true, y_pred, average="weighted"))


# --- topic rule-based ----------------------------------------------------------------------

def test_topic_rates_literal_definition():
    gold = ["a", "a", "b", "b", NONE_TOPIC, NONE_TOPIC, "c", "c", "c", "a"]
    pred = ["a", "b", "b", None, NONE_TOPIC, "a", "c", "", "c", "a"]
    r = topic_rates(gold, pred)
    # non classificati: idx 3, 4, 7 → 30% ; errati: idx 1 (b≠a), idx 5 (gold nessuno, pred a) → 20%
    assert r["unclassified"] == pytest.approx(30.0)
    assert r["misclassification"] == pytest.approx(20.0)
    assert r["n"] == 10


def test_topic_rates_variant_true_none_not_counted_as_unclassified():
    gold = ["a", NONE_TOPIC, NONE_TOPIC, "b"]
    pred = [NONE_TOPIC, NONE_TOPIC, "a", "b"]
    lit = topic_rates(gold, pred)
    alt = topic_rates(gold, pred, exclude_true_none_from_unclassified=True)
    assert lit["unclassified"] == pytest.approx(50.0)
    assert alt["unclassified"] == pytest.approx(25.0)
    assert lit["misclassification"] == alt["misclassification"] == pytest.approx(25.0)


# --- topic non supervisionato --------------------------------------------------------------

def test_topic_diversity():
    topics = [["mutuo", "tasso", "rata"], ["truffa", "sms", "rata"]]
    assert topic_diversity(topics, top_k=3) == pytest.approx(5 / 6 * 100)
    assert topic_diversity([["a", "b"], ["c", "d"]], top_k=25) == pytest.approx(100.0)


DOCS = [
    ["mutuo", "tasso", "rata"],
    ["mutuo", "tasso"],
    ["truffa", "sms"],
    ["truffa", "sms", "phishing"],
    ["mutuo", "tasso", "banca"],
]


def test_npmi_perfect_and_never_cooccurring():
    assert coherence_npmi([["mutuo", "tasso"]], DOCS) == pytest.approx(1.0)
    assert coherence_npmi([["mutuo", "truffa"]], DOCS) == pytest.approx(-1.0)


def test_npmi_absent_word_is_penalised():
    assert coherence_npmi([["mutuo", "inesistente"]], DOCS) == pytest.approx(-1.0)


def test_npmi_hand_computed():
    # p(mutuo)=3/5, p(rata)=1/5, p(mutuo,rata)=1/5 → pmi=log(1/5 / (3/25)) ; npmi=pmi/-log(1/5)
    expected = math.log((1 / 5) / (3 / 5 * 1 / 5)) / -math.log(1 / 5)
    assert coherence_npmi([["mutuo", "rata"]], DOCS) == pytest.approx(expected)


def test_umass_hand_computed():
    # coppia (tasso|mutuo): log((D(mutuo,tasso)+1)/D(mutuo)) = log(4/3)
    assert coherence_umass([["mutuo", "tasso"]], DOCS) == pytest.approx(math.log(4 / 3))


def test_topics_need_two_words():
    with pytest.raises(ValueError):
        coherence_npmi([["solo"]], DOCS)


def test_cv_optional():
    try:
        import gensim  # noqa: F401
    except ImportError:
        assert coherence_cv([["mutuo", "tasso"]], DOCS) is None
    else:
        assert coherence_cv([["mutuo", "tasso", "rata"]], DOCS) is not None


def test_to_percent_coherence():
    assert to_percent_coherence(1.0, "npmi") == pytest.approx(100.0)
    assert to_percent_coherence(-1.0, "npmi") == pytest.approx(0.0)
    assert to_percent_coherence(0.62, "cv") == pytest.approx(62.0)
    assert to_percent_coherence(-2.3, "umass") is None
    with pytest.raises(ValueError):
        to_percent_coherence(0.5, "boh")


# --- bootstrap -----------------------------------------------------------------------------

def test_bootstrap_ci_deterministic_and_brackets_point_estimate():
    y_true = [N] * 30 + [NE] * 30
    y_pred = [N] * 24 + [NE] * 6 + [NE] * 27 + [N] * 3

    def prec(t, p):
        return negative_precision_recall(t, p)[0]

    lo, hi = bootstrap_ci(prec, y_true, y_pred, n=300, seed=1)
    assert (lo, hi) == bootstrap_ci(prec, y_true, y_pred, n=300, seed=1)
    assert lo <= prec(y_true, y_pred) <= hi
    assert lo < hi
