import pytest

from reptech_ml.dictionaries import Entity
from reptech_ml.entities import EntityMatcher, target_of


def _ent(eid, name, keywords=(), accounts=None):
    return Entity(id=eid, name=name, vat=None, abi=None, accounts=accounts or {},
                  keywords=tuple(keywords), category=None, stats={})


@pytest.fixture
def matcher():
    return EntityMatcher([
        _ent("xyz", "Banca XYZ S.p.A.", ["xyz bank"], {"x": ("bancaxyz",), "facebook": ("bancaxyz.official",)}),
        _ent("abc", "Banca ABC", [], {"x": ("banca_abc",)}),
        _ent("xyzlife", "Banca XYZ Vita", []),
    ])


def _kinds(hits):
    return [(h.entity_id, h.kind) for h in hits]


def test_explicit_vs_implicit(matcher):
    # esempi del capitolato (RF-SOCIAL-OBB-003)
    assert _kinds(matcher.match("@bancaxyz ho chiamato al call center senza ricevere risposte")) == [("xyz", "explicit")]
    assert _kinds(matcher.match("L'inchiesta giornalistica su Banca XYZ è molto interessante")) == [("xyz", "implicit")]


def test_legal_suffix_and_case_ignored(matcher):
    assert _kinds(matcher.match("banca xyz spa ha chiuso")) == [("xyz", "implicit")]
    assert _kinds(matcher.match("XYZ BANK down")) == [("xyz", "implicit")]


def test_explicit_wins_when_both_present(matcher):
    hits = matcher.match("Banca XYZ vergogna @BancaXYZ rispondete")
    assert _kinds(hits) == [("xyz", "explicit")]
    assert len(hits[0].spans) == 2


def test_no_substring_false_positive(matcher):
    assert matcher.match("bancaxyzabc non esiste, e nemmeno @bancaxyz2") == []


def test_longest_match_wins_on_overlap(matcher):
    # "Banca XYZ Vita" è un altro ente: non va letto come "Banca XYZ"
    assert _kinds(matcher.match("Polizza di Banca XYZ Vita")) == [("xyzlife", "implicit")]


def test_multiple_entities_in_order(matcher):
    assert _kinds(matcher.match("Meglio @banca_abc di Banca XYZ")) == [("abc", "explicit"), ("xyz", "implicit")]


def test_handle_with_dot(matcher):
    assert _kinds(matcher.match("scrivete a @bancaxyz.official")) == [("xyz", "explicit")]


def test_mask_target_aware(matcher):
    assert matcher.mask("Meglio Banca XYZ di Banca ABC", "xyz") == "Meglio [ENTE_TARGET] di [ENTE_ALTRO]"
    assert matcher.mask("@bancaxyz ciao Banca ABC", "xyz") == "@[ENTE_TARGET] ciao [ENTE_ALTRO]"
    assert matcher.mask("Banca XYZ e Banca ABC", None) == "[ENTE] e [ENTE]"
    assert matcher.mask("niente enti qui", "xyz") == "niente enti qui"


def test_substitute_for_bias_test(matcher):
    assert matcher.substitute("Banca XYZ mi ha bloccato il conto, @bancaxyz rispondi", "xyz",
                              "Banca Neutra") == "Banca Neutra mi ha bloccato il conto, @bancaneutra rispondi"
    # gli altri enti restano intatti
    assert matcher.substitute("Banca XYZ meglio di Banca ABC", "xyz", "Banca Neutra") == "Banca Neutra meglio di Banca ABC"


def test_target_prefers_explicit(matcher):
    assert target_of(matcher.match("Banca ABC meglio, @bancaxyz vergogna")).entity_id == "xyz"
    assert target_of(matcher.match("Banca ABC e Banca XYZ")).entity_id == "abc"
    assert target_of([]) is None


def test_email_and_hashtag(matcher):
    assert matcher.match("scrivete a info@bancaxyz.it") == []          # email: non è un ente
    assert _kinds(matcher.match("#bancaxyz servizio pessimo")) == [("xyz", "implicit")]


def test_legal_suffix_absorbed_in_mask(matcher):
    assert matcher.mask("Banca XYZ, S.p.A. comunica", "xyz") == "[ENTE_TARGET] comunica"
