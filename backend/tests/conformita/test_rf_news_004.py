"""Giudizio degli articoli: cinque classi e score in [-1, +1] con una cifra decimale, sempre dentro
l'intervallo della classe assegnata."""
import pytest

from app.reptech.core.labels import (CLASS_BOUNDS, DECIMALS, SENTIMENT_CLASSES, coherent_score, resolve_score,
                                     score_to_class)

pytestmark = pytest.mark.requisito("RF-NEWS-OBB-004")

PROPOSTI = [round(-1 + i / 100, 2) for i in range(201)]                   # da -1,00 a +1,00 a passi di 0,01


def test_le_cinque_classi_del_requisito():
    """Le classi sono esattamente le cinque del requisito, in quest'ordine."""
    assert SENTIMENT_CLASSES == ("fortemente negativo", "negativo", "neutro", "positivo", "fortemente positivo")
    assert set(CLASS_BOUNDS) == set(SENTIMENT_CLASSES)


def test_una_cifra_decimale_per_le_news():
    """Per gli articoli lo score ha una cifra decimale (per i post due)."""
    assert DECIMALS["news"] == 1


@pytest.mark.parametrize("classe", SENTIMENT_CLASSES)
def test_score_con_una_cifra_decimale_dentro_la_classe(classe):
    """Qualunque score proposto, quello salvato per un articolo ha al più una cifra decimale ed è
    nell'intervallo della classe."""
    for proposto in PROPOSTI:
        v = coherent_score(classe, proposto, "news")
        assert round(v, 1) == v and -1.0 <= v <= 1.0, (classe, proposto, v)
        assert score_to_class(v) == classe, (classe, proposto, v)


@pytest.mark.parametrize("classe", SENTIMENT_CLASSES)
def test_score_senza_proposta_valida(classe):
    """Senza score proposto, o con uno non valido, vale il valore della classe, sempre a una cifra decimale."""
    for proposto in (None, "x", 3.0):
        v, _ = resolve_score(classe, "news", proposto)
        assert round(v, 1) == v and score_to_class(v) == classe
