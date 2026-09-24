import pytest

from reptech_ml.labels import (
    CLASS_VALUES,
    NEGATIVE_CLASSES,
    SENTIMENT_CLASSES,
    coherent_score,
    expected_score,
    normalize_label,
    score_to_class,
)


def test_five_ordered_classes():
    assert SENTIMENT_CLASSES == ("fortemente negativo", "negativo", "neutro",
                                 "positivo", "fortemente positivo")
    assert NEGATIVE_CLASSES == {"fortemente negativo", "negativo"}
    assert CLASS_VALUES == (-1.0, -0.5, 0.0, 0.5, 1.0)


@pytest.mark.parametrize("score,label", [
    (-1.0, "fortemente negativo"), (-0.6, "fortemente negativo"),
    (-0.59, "negativo"), (-0.2, "negativo"),
    (-0.19, "neutro"), (0.0, "neutro"), (0.19, "neutro"),
    (0.2, "positivo"), (0.59, "positivo"),
    (0.6, "fortemente positivo"), (1.0, "fortemente positivo"),
])
def test_score_to_class_bounds(score, label):
    assert score_to_class(score) == label


def test_score_to_class_rejects_out_of_range():
    with pytest.raises(ValueError):
        score_to_class(1.01)


@pytest.mark.parametrize("source", ["post", "news"])
@pytest.mark.parametrize("raw", [-1, -0.61, -0.6, -0.4, -0.2, -0.05, 0, 0.2, 0.4, 0.6, 0.61, 1])
@pytest.mark.parametrize("label", SENTIMENT_CLASSES)
def test_coherent_score_never_contradicts_label(label, raw, source):
    s = coherent_score(label, raw, source)
    assert score_to_class(s) == label
    assert s == round(s, 2 if source == "post" else 1)


def test_decimals_per_source():
    assert coherent_score("negativo", -0.4444, "post") == -0.44
    assert coherent_score("negativo", -0.4444, "news") == -0.4


def test_coherent_score_rejects_unknown_source():
    with pytest.raises(ValueError):
        coherent_score("neutro", 0, "forum")


def test_expected_score():
    assert expected_score([0, 0, 1, 0, 0]) == 0.0
    assert expected_score([1, 0, 0, 0, 0]) == -1.0
    assert expected_score([0, 0.5, 0, 0.5, 0]) == 0.0
    with pytest.raises(ValueError):
        expected_score([1, 0, 0])


@pytest.mark.parametrize("raw,label", [
    (" Molto Negativo ", "fortemente negativo"),
    ("NEGATIVO", "negativo"),
    ("neutrale", "neutro"),
    ("fortemente-positivo", "fortemente positivo"),
    ("molto positivo", "fortemente positivo"),
])
def test_normalize_label_synonyms(raw, label):
    assert normalize_label(raw) == label


def test_normalize_label_unknown():
    with pytest.raises(ValueError):
        normalize_label("arrabbiato")
