import pytest

from app.metrics.theme_manual import (
    KW_MAX, MAX_KEYWORDS, MAX_THEMES, NAME_MAX, ManualThemesError,
    manual_warnings, normalize_manual_taxonomy,
)
from app.metrics.themes import assign_themes


def _codes(exc):
    return [e["code"] for e in exc.value.errors]


def _t(name="Mutui", kws=("mutuo", "prestito"), **kw):
    return {"name": name, "keywords": list(kws), **kw}


def test_basic_shape_and_ids():
    out = normalize_manual_taxonomy([_t()], None)
    assert out == [{"id": "mutui", "name": "Mutui", "description": "", "keywords": ["mutuo", "prestito"]}]


def test_error_shape_is_structured_italian():
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([_t(name="  ")], None)
    err = e.value.errors[0]
    assert set(err) == {"theme", "keyword", "code", "text"}
    assert err["code"] == "name_empty" and err["theme"] == 0 and err["text"]


def test_no_themes_and_too_many():
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([], None)
    assert _codes(e) == ["no_themes"]
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([_t(name=f"T{i}") for i in range(500)], None)
    assert _codes(e) == ["too_many_themes"]
    normalize_manual_taxonomy([_t(name=f"T{i}") for i in range(MAX_THEMES)], None)


def test_name_errors():
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([_t(name="x" * (NAME_MAX + 1))], None)
    assert _codes(e) == ["name_too_long"]
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([_t(name="Prezzi"), _t(name=" prezzi ")], None)
    assert _codes(e) == ["name_duplicate"] and e.value.errors[0]["theme"] == 1


def test_keyword_errors():
    cases = {
        "no_keywords": _t(kws=[]),
        "too_many_keywords": _t(kws=[f"parola{i}" for i in range(MAX_KEYWORDS + 1)]),
        "keyword_too_short": _t(kws=["ab"]),
        "keyword_too_long": _t(kws=["x" * (KW_MAX + 1)]),
        "keyword_invalid": _t(kws=["a\nb c"]),
        "keyword_stopword": _t(kws=["della"]),
    }
    for code, item in cases.items():
        with pytest.raises(ManualThemesError) as e:
            normalize_manual_taxonomy([item], None)
        assert code in _codes(e), code
    assert any(e["keyword"] == "della" for e in e.value.errors)


def test_huge_keyword_is_error_not_slow():
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([_t(kws=["a" * 10000])], None)
    assert _codes(e) == ["keyword_too_long"]


def test_dedupe_whitespace_nfc():
    out = normalize_manual_taxonomy([_t(kws=["Mutuo", "mutuo ", "  tasso   fisso "])], None)
    assert out[0]["keywords"] == ["Mutuo", "tasso fisso"]
    out = normalize_manual_taxonomy([_t(kws=["città"])], None)
    assert out[0]["keywords"] == ["città"] and out[0]["keywords"][0] == "città"


def test_ids_kept_from_previous_with_description():
    prev = [{"id": "casa", "name": "Casa", "description": "Tema casa", "keywords": ["x"]},
            {"id": "prezzi", "name": "Prezzi", "description": "", "keywords": ["y"]}]
    out = normalize_manual_taxonomy([_t(name="Abitazione", id="casa"), _t(name="Prezzi!")], prev)
    assert out[0]["id"] == "casa" and out[0]["description"] == "Tema casa"
    assert out[1]["id"] == "prezzi-2" and out[1]["description"] == ""


def test_emoji_name_slug_gets_suffix():
    out = normalize_manual_taxonomy([_t(name="\U0001F600"), _t(name="\U0001F680")], None)
    assert [t["id"] for t in out] == ["tema", "tema-2"]


def test_unknown_id_is_treated_as_new():
    out = normalize_manual_taxonomy([_t(name="Nuovo", id="inventato")], [])
    assert out[0]["id"] == "nuovo"


def test_regex_parity_with_assign_themes():
    kws = ["c++", "(promo)", "l'acqua", "Città", "#saldi", "e-commerce"]
    tax = normalize_manual_taxonomy([_t(name=f"T{i}", kws=[k]) for i, k in enumerate(kws)], None)
    assert [t["keywords"][0] for t in tax] == kws
    texts = {
        0: "programmo in C++ ogni giorno", 1: "ecco la (promo) di oggi",
        2: "l'acqua è fredda", 3: "bella CITTÀ antica", 4: "grandi #saldi estivi",
        5: "negozio e-commerce nuovo",
        6: "il cittadino vota", 7: "ecommerce senza trattino", 8: "c+ non basta",
    }
    rows = [{"id": i, "text": t} for i, t in texts.items()]
    by, _ = assign_themes(rows, tax)
    for i, t in enumerate(tax):
        assert [r["id"] for r in by[t["id"]]] == [i], t["keywords"]


def test_warnings():
    tax = normalize_manual_taxonomy(
        [_t(name="A", kws=["fiat", "gas", "oggi nuovo", "condiviso"]),
         _t(name="B", kws=["Condiviso", "altro tema"])], None)
    texts = ["oggi nuovo qui"] * 60 + ["altro"] * 10
    w = manual_warnings(tax, [{"name": "Fiat", "keywords": []}], texts)
    by = {(x["theme_id"], x["keyword"].lower(), x["code"]) for x in w}
    assert ("a", "fiat", "brand") in by
    assert ("a", "gas", "short") in by
    assert ("a", "oggi nuovo", "generic") in by
    assert ("a", "condiviso", "shared") in by and ("b", "condiviso", "shared") in by
    g = next(x for x in w if x["code"] == "generic")
    assert g["share"] > 0.5


def test_warnings_small_sample_skips_generic():
    tax = normalize_manual_taxonomy([_t(kws=["mutuo"])], None)
    assert manual_warnings(tax, [], ["mutuo"] * 10) == []


# --- Fix round 1 ------------------------------------------------------------------------------

def test_non_str_id_is_ignored_not_500():
    out = normalize_manual_taxonomy([_t(id=["x"]), _t(name="Altro", id={"a": 1})],
                                    [{"id": "mutui", "name": "Mutui", "description": "d", "keywords": ["mutuo"]}])
    assert [t["id"] for t in out] == ["mutui-2", "altro"]  # lista/dict non sono id validi
    assert out[0]["description"] == ""


def test_name_must_be_string_without_control_chars():
    for bad in (["a"], {"a": 1}, 12):
        with pytest.raises(ManualThemesError) as e:
            normalize_manual_taxonomy([_t(name=bad)], None)
        assert _codes(e) == ["name_invalid"]
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([_t(name="Mu\x00tui")], None)
    assert _codes(e) == ["name_invalid"]
    assert e.value.errors[0]["text"]


def test_invisible_chars_in_keyword_rejected():
    for bad in ("mu​tuo", "﻿mutuo", "mu tuo", "mu⁠tuo", "mu tuo"):
        with pytest.raises(ManualThemesError) as e:
            normalize_manual_taxonomy([_t(kws=[bad])], None)
        assert _codes(e) == ["keyword_invalid"], bad
        assert "invisibil" in e.value.errors[0]["text"]


def test_typographic_apostrophe_saves_both_forms_with_warning():
    """I-C (fix round 1): l'oracolo legge il testo grezzo, quindi si salvano ENTRAMBE le forme."""
    out = normalize_manual_taxonomy([_t(kws=["l’acqua", "d‘oro", "dell'olio", "unʼaltra"])], None)
    assert out[0]["keywords"] == ["l'acqua", "l’acqua", "d'oro", "d’oro", "dell'olio", "dell’olio",
                                  "un'altra", "un’altra"]
    w = manual_warnings(out, None, [])
    ap = [x for x in w if x["code"] == "apostrophe"]
    assert [x["keyword"] for x in ap] == ["l'acqua", "d'oro", "dell'olio", "un'altra"]  # una volta per coppia
    assert ap[0]["variant"] == "l’acqua" and "entrambe" in ap[0]["text"]
    assert not any(x["code"] == "shared" for x in w)
    by, _ = assign_themes([{"id": 1, "text": "l'acqua"}, {"id": 2, "text": "l’acqua è fredda"},
                           {"id": 3, "text": "acqua"}], out)
    assert [r["id"] for r in by["mutui"]] == [1, 2]


def test_apostrophe_forms_deduplicated_and_count_against_cap():
    out = normalize_manual_taxonomy([_t(kws=["l'acqua", "l’acqua", "L’ACQUA"])], None)
    assert out[0]["keywords"] == ["l'acqua", "l’acqua"]
    kws = [f"parola{chr(97 + i)}" for i in range(MAX_KEYWORDS - 1)] + ["l'acqua"]
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([_t(kws=kws)], None)
    assert "too_many_keywords" in _codes(e)


def test_duplicate_names_casefold_nfc():
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([_t(name="Strasse"), _t(name="STRAßE")], None)
    assert "name_duplicate" in _codes(e)
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([_t(name="Città"), _t(name="Città")], None)
    assert "name_duplicate" in _codes(e)


def test_huge_keyword_list_rejected_early_and_bounded():
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([_t(kws=["x"] * (10 * MAX_KEYWORDS + 1))], None)
    assert _codes(e) == ["too_many_keywords"]


def test_non_string_keyword_is_error_not_dropped():
    with pytest.raises(ManualThemesError) as e:
        normalize_manual_taxonomy([_t(kws=["mutuo", ["x"], None])], None)
    assert _codes(e) == ["keyword_invalid", "keyword_invalid"]


# --- Fix round 1 (I-A): frequenza documentale calcolata una volta sola -----------------------
import re as _re  # noqa: E402
import time as _time  # noqa: E402

from app.metrics.theme_manual import DocIndex  # noqa: E402

_TRICKY_TEXTS = [
    "Bella CITTÀ antica", "la città di notte", "il cittadino vota", "l'acqua è fredda", "l’acqua calda",
    "programmo in C++ ogni giorno", "c+ non basta", "grandi #saldi estivi", "saldi di fine stagione",
    "negozio e-commerce nuovo", "ecommerce", "tasso fisso conveniente", "tasso  fisso doppio spazio",
    "tasso, fisso", "mutuo2026 promo", "MUTUO casa", "mutuo_casa", "Perché no", "perche no", "ÉCOLE",
    "école française", "über alles", "Über", "naïve idea", "(promo) oggi", "promo",
]
_TRICKY_KWS = ["città", "Città", "l'acqua", "l’acqua", "c++", "#saldi", "saldi", "e-commerce", "tasso fisso",
               "mutuo", "perché", "école", "über", "naïve", "(promo)", "promo", "fisso", "tasso fisso conveniente"]


def _regex_df(kw, texts):
    pat = _re.compile(r"(?<!\w)%s(?!\w)" % _re.escape(kw), _re.IGNORECASE | _re.UNICODE)
    return sum(1 for x in texts if pat.search(x))


def test_doc_index_equivalent_to_real_matcher_on_tricky_keywords():
    idx = DocIndex(_TRICKY_TEXTS)
    for kw in _TRICKY_KWS:
        assert idx.doc_count(kw) == _regex_df(kw, _TRICKY_TEXTS), kw
        assert idx.doc_count(kw) == sum(1 for x in _TRICKY_TEXTS if assign_themes(
            [{"text": x}], [{"id": "t", "keywords": [kw]}])[1]), kw


def test_generic_warning_same_with_index_or_list():
    texts = [f"prezzo del prodotto{i} l’acqua" for i in range(60)]
    tax = normalize_manual_taxonomy([_t(kws=["prezzo", "l'acqua", "prodotto"])], None)
    a = manual_warnings(tax, None, texts)
    b = manual_warnings(tax, None, DocIndex(texts))
    assert a == b
    gen = {x["keyword"] for x in a if x["code"] == "generic"}
    assert gen == {"prezzo", "l’acqua"}


def test_generic_check_is_fast_with_many_keywords():
    """600 parole chiave x 3000 testi lunghi (stile news): il controllo deve restare sotto pochi secondi."""
    import random
    rnd = random.Random(3)
    vocab = [f"parola{i}" for i in range(400)] + ["mutuo", "tasso", "fisso", "c++", "l'acqua", "città"]
    texts = [" ".join(rnd.choice(vocab) for _ in range(600)) for _ in range(3000)]  # ~4.500 car.
    kws = [f"parola{i}" for i in range(300)] + [f"parola{i} parola{i + 1}" for i in range(280)] + \
          ["c++", "l'acqua", "città", "#parola1", "e-parola2"] * 4
    tax = [{"id": f"t{j}", "name": f"T{j}", "keywords": kws[j * 30:(j + 1) * 30]} for j in range(20)]
    t0 = _time.perf_counter()
    manual_warnings(tax, None, texts)
    assert _time.perf_counter() - t0 < 5.0
