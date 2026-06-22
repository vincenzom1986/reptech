from app.ingest.ai.mapping_suggest import FakeMappingSuggester
from app.ingest.mapping import propose_mapping


def _by_col(proposals):
    return {p.column: p for p in proposals}


def test_heuristic_exact_alias_match():
    props = _by_col(propose_mapping(["Author", "Message", "Likes"], []))
    assert props["Author"].canonical_field == "author_handle"
    assert props["Author"].source == "heuristic"
    assert props["Message"].canonical_field == "text"
    assert props["Likes"].canonical_field == "likes"


def test_template_takes_priority():
    template = {"Autore": "author_handle"}
    props = _by_col(propose_mapping(["Autore"], [], template=template))
    assert props["Autore"].canonical_field == "author_handle"
    assert props["Autore"].source == "template"
    assert props["Autore"].confidence == 1.0


def test_ai_fallback_for_unresolved_columns():
    suggester = FakeMappingSuggester({"Xyz": "text"})
    props = _by_col(propose_mapping(["Xyz"], [{"Xyz": "ciao"}], suggester=suggester))
    assert props["Xyz"].canonical_field == "text"
    assert props["Xyz"].source == "ai"


def test_unmapped_when_no_match_and_no_suggester():
    props = _by_col(propose_mapping(["Zzz"], []))
    assert props["Zzz"].canonical_field is None
    assert props["Zzz"].source == "unmapped"
