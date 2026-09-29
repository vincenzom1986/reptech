import pytest

from app.reptech.core.lexicon import LexiconReptechClassifier, classify_text
from app.reptech.core.llm_labeler import LabelItem


@pytest.mark.parametrize("text,src,cls,inter", [
    ("@[ENTE_TARGET] mi avete truffato, vergogna", "post", "fortemente negativo", True),
    ("@[ENTE_TARGET] l'app non funziona da ieri", "post", "negativo", True),
    ("Qualcuno sa come posso chiudere il conto con [ENTE_TARGET]?", "post", "neutro", True),
    ("[ENTE_TARGET] ha pubblicato i risultati trimestrali", "post", "neutro", False),
    ("Grazie [ENTE_TARGET], problema risolto in giornata", "post", "positivo", False),
    ("[ENTE_TARGET] è la migliore banca, eccezionale!", "post", "fortemente positivo", False),
    ("[ENTE_TARGET] multata dall'autorità", "news", "fortemente negativo", None),
])
def test_classify_text(text, src, cls, inter):
    assert classify_text(text, src) == (cls, inter)


def test_classifier_interface():
    out = LexiconReptechClassifier().classify([LabelItem("1", "post", "@[ENTE_TARGET] aiuto conto bloccato")], [])
    assert out[0].sentiment == "negativo" and out[0].interlocution is True and out[0].labeler == "lexicon@v1"
