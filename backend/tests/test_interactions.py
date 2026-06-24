from app.metrics.aggregate import interactions, summarize


def test_interactions_sums_components_when_present():
    assert interactions({"likes": 3, "comments": 1, "shares": 2}) == 6


def test_interactions_partial_components_other_none_as_zero():
    # likes presente → usa i componenti; comments/shares None → 0; nessun fallback
    assert interactions({"likes": 5}) == 5


def test_interactions_zero_component_present_no_fallback():
    # likes=0 è PRESENTE (la colonna esiste) → niente fallback all'aggregato
    assert interactions({"likes": 0, "engagement": 99}) == 0


def test_interactions_fallback_to_engagement_when_no_components():
    assert interactions({"engagement": 42}) == 42


def test_interactions_empty_row_is_zero():
    assert interactions({}) == 0.0


def test_summarize_adds_total_interactions_and_keeps_engagement():
    rows = [{"likes": 2, "shares": 1, "engagement": 0}, {"likes": 4}]
    s = summarize(rows)
    assert s["total_interactions"] == 7        # (2+1) + 4
    assert s["total_engagement"] == 0.0        # campo aggregato grezzo INVARIATO
