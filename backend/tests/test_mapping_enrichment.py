from app.ingest.ai.mapping_suggest import FakeMappingSuggester
from app.ingest.mapping import propose_mapping


def _canon(headers):
    """Helper to extract canonical field mapping from header list.

    Passes an empty FakeMappingSuggester so the test is isolated from the AI
    fallback path: every assertion verifies the pure heuristic alias matching.
    """
    proposals = propose_mapping(headers, [], suggester=FakeMappingSuggester({}))
    return {p.column: p.canonical_field for p in proposals}


def test_sprinklr_enrichment_headers_mapped():
    """Verify Sprinklr/BW enrichment headers map to canonical fields."""
    m = _canon(["Spam", "SenderInfluencerScore", "Domain", "SenderGender", "SocialNetwork", "MediaTypeList"])
    assert m["Spam"] == "spam"
    assert m["SenderInfluencerScore"] == "influencer_score"
    assert m["Domain"] == "domain"
    assert m["SenderGender"] == "gender"
    assert m["SocialNetwork"] == "channel"
    assert m["MediaTypeList"] == "media_type"
