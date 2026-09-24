from pathlib import Path

from reptech_ml import guidelines as g
from reptech_ml.labels import SENTIMENT_CLASSES

DOC = Path(__file__).resolve().parents[2] / "docs" / "reptech" / "linee-guida-annotazione.md"


def test_every_class_has_definition_and_examples():
    assert set(g.SENTIMENT_DEFINITIONS) == set(SENTIMENT_CLASSES)
    for c in SENTIMENT_CLASSES:
        d = g.SENTIMENT_DEFINITIONS[c]
        assert len(d["definizione"]) > 40
        assert len(d["esempi"]) >= 2


def test_examples_are_masked():
    """Gli esempi usano il segnaposto, mai nomi reali: stesso input che vedranno modello e LLM."""
    for d in g.SENTIMENT_DEFINITIONS.values():
        for e in d["esempi"]:
            assert "[ENTE_TARGET]" in e or "[ENTE" not in e


def test_interlocution_has_positive_and_negative_examples():
    assert g.INTERLOCUTION_DEFINITION["esempi_si"] and g.INTERLOCUTION_DEFINITION["esempi_no"]


def test_markdown_doc_in_sync_with_module():
    assert DOC.read_text(encoding="utf-8") == g.render_markdown(), (
        "doc disallineato: cd backend && python -m app.reptech.core.guidelines > ../docs/reptech/linee-guida-annotazione.md")
