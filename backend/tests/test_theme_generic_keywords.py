"""Keywords that match most of the corpus (brand names, 'AI' == Italian 'ai', 'bonus')
turn one theme into a catch-all; the generator must prune them."""

from app.ai.themes import LiteLLMThemeGenerator, brand_terms, prune_generic_keywords

TAX = [
    {"id": "tech", "name": "Tech", "description": "", "keywords": ["AI", "intelligenza artificiale", "dogane"]},
    {"id": "gioco", "name": "Gioco", "description": "", "keywords": ["ADM", "slot machine"]},
    {"id": "solo-brand", "name": "Solo brand", "description": "", "keywords": ["dogane e monopoli"]},
]
BRANDS = [{"name": "ADM", "keywords": ["ADM", "dogane e monopoli"]}]


def _sample(n: int, generic: str) -> list[dict]:
    return [{"text": f"testo {i} con la parola {generic} dentro"} for i in range(n)] + \
           [{"text": f"altro testo {i} sulle slot machine"} for i in range(n // 4)]


def test_brand_terms_include_names_and_keywords_lowercased():
    assert brand_terms(BRANDS) == {"adm", "dogane e monopoli"}
    assert brand_terms(None) == set()


def test_prune_drops_short_brand_and_generic_keywords():
    sample = _sample(80, "AI")
    pruned, dropped = prune_generic_keywords(TAX, sample, BRANDS)
    by_id = {t["id"]: t for t in pruned}
    assert by_id["tech"]["keywords"] == ["intelligenza artificiale"]
    assert by_id["gioco"]["keywords"] == ["slot machine"]
    assert "solo-brand" not in by_id  # no keywords left -> theme removed
    reasons = {(d["theme"], d["keyword"]): d["reason"] for d in dropped}
    assert reasons[("tech", "AI")] == "too_short"
    assert reasons[("tech", "dogane")] == "brand"
    assert reasons[("gioco", "ADM")] == "brand"
    assert reasons[("solo-brand", "dogane e monopoli")] == "brand"


def test_prune_drops_keyword_covering_more_than_half_of_sample():
    sample = _sample(80, "bonus")
    tax = [{"id": "promo", "name": "Promo", "description": "", "keywords": ["bonus", "jackpot"]}]
    pruned, dropped = prune_generic_keywords(tax, sample, [])
    assert pruned[0]["keywords"] == ["jackpot"]
    assert dropped == [{"theme": "promo", "keyword": "bonus", "reason": "generic", "share": 0.8}]


def test_prune_skips_coverage_rule_on_tiny_samples():
    sample = [{"text": "consegna in ritardo"}, {"text": "consegna veloce"}, {"text": "prezzo alto"}]
    tax = [{"id": "consegne", "name": "Consegne", "description": "", "keywords": ["consegna"]}]
    pruned, dropped = prune_generic_keywords(tax, sample, [])
    assert pruned == tax
    assert dropped == []


def test_prompt_lists_excluded_terms_and_asks_for_specific_themes():
    prompt = LiteLLMThemeGenerator()._build_prompt([{"text": "x"}], exclude_terms=["ADM", "dogane e monopoli"])
    assert "ADM" in prompt and "dogane e monopoli" in prompt
    assert "mutuamente esclusivi" in prompt.lower() or "mutuamente esclusiv" in prompt.lower()
    assert "almeno 4" in prompt


def test_coverage_uses_strided_corpus_when_given():
    sample = [{"text": "raro"} for _ in range(60)]  # the sample alone would keep everything
    corpus = [f"post {i} con bonus" for i in range(3000)] + [f"post {i} senza" for i in range(1000)]
    tax = [{"id": "promo", "name": "Promo", "description": "", "keywords": ["bonus", "jackpot"]}]
    pruned, dropped = prune_generic_keywords(tax, sample, [], corpus_texts=corpus)
    assert pruned[0]["keywords"] == ["jackpot"]
    assert dropped[0]["reason"] == "generic" and 0.7 <= dropped[0]["share"] <= 0.8
