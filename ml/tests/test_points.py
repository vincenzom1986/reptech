import pytest

from reptech_ml.eval.points import (
    RDI_MARGIN_TARGET,
    RDI_THRESHOLD,
    points_misclassification,
    points_precision,
    points_recall,
    points_unclassified,
    rdi_total,
    requirement_points,
)


# Tab. 4 (precision) = Tab. 6 (macro-F1) = Tab. 7 (coherence/diversity): <50→0, passo 5, ≥95→10
@pytest.mark.parametrize("pct,pts", [
    (0, 0), (49.999, 0), (50, 1), (54.999, 1), (55, 2), (60, 3), (65, 4), (70, 5),
    (75, 6), (80, 7), (85, 8), (89.99, 8), (90, 9), (94.999, 9), (95, 10), (100, 10),
])
def test_precision_table(pct, pts):
    assert points_precision(pct) == pts


def test_float_noise_on_border():
    assert points_precision(0.1 + 0.2 + 54.7) == 2          # 55.000000000000004 → 55
    assert points_precision(55 - 1e-12) == 2                # rumore float sotto il bordo


# Tab. 5 (recall): <60→0, passo 4, ≥96→10
@pytest.mark.parametrize("pct,pts", [
    (59.9, 0), (60, 1), (63.99, 1), (64, 2), (68, 3), (72, 4), (76, 5),
    (80, 6), (84, 7), (88, 8), (92, 9), (95.99, 9), (96, 10), (100, 10),
])
def test_recall_table(pct, pts):
    assert points_recall(pct) == pts


# Tab. 8 (misclassification): >20→0; (18,20]→1 … (2,4]→9; <2→10
@pytest.mark.parametrize("pct,pts", [
    (100, 0), (20.01, 0), (20, 1), (18.01, 1), (18, 2), (16, 3), (14, 4), (12, 5),
    (10, 6), (8, 7), (6, 8), (4, 9), (2.01, 9),
    (2, 9),        # ambiguo nel bando: nessuna riga copre 2% esatto → scelta conservativa
    (1.99, 10), (0, 10),
])
def test_misclassification_table(pct, pts):
    assert points_misclassification(pct) == pts


# Tab. 9 (unclassified): >30→0; (27,30]→1 … (3,6]→9; <3→10
@pytest.mark.parametrize("pct,pts", [
    (30.1, 0), (30, 1), (27.01, 1), (27, 2), (24, 3), (21, 4), (18, 5), (15, 6),
    (12, 7), (9, 8), (6, 9), (3.01, 9),
    (3, 9),        # ambiguo nel bando → scelta conservativa
    (2.99, 10), (0, 10),
])
def test_unclassified_table(pct, pts):
    assert points_unclassified(pct) == pts


@pytest.mark.parametrize("fn", [points_precision, points_recall,
                                points_misclassification, points_unclassified])
def test_rejects_out_of_range(fn):
    with pytest.raises(ValueError):
        fn(-0.1)
    with pytest.raises(ValueError):
        fn(100.1)


def test_requirement_is_mean():
    assert requirement_points(9, 6, 8) == pytest.approx(23 / 3)
    with pytest.raises(ValueError):
        requirement_points()


def test_rdi_total_and_threshold():
    assert RDI_THRESHOLD == 6
    assert RDI_MARGIN_TARGET == 9
    assert rdi_total(2.0, 1.5, 3.0) == pytest.approx(6.5)
