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


def test_heuristic_maps_brandwatch_camelcase_columns():
    # Real Brandwatch "Conversation Stream" export column names (camelCase + compound),
    # which the heuristic previously failed to map -> author/date/followers/id stayed empty.
    headers = [
        "UniversalMessageId", "SocialNetwork", "SenderScreenName", "Sender Followers Count",
        "Message", "CreatedTime", "Language", "CountryCode", "MediaTypeList", "Permalink",
        "Retweets", "Favorites", "Sentiment",
    ]
    props = _by_col(propose_mapping(headers, []))
    assert props["SenderScreenName"].canonical_field == "author_handle"
    assert props["CreatedTime"].canonical_field == "published_at"
    assert props["Sender Followers Count"].canonical_field == "author_followers"
    assert props["UniversalMessageId"].canonical_field == "external_id"
    assert props["CountryCode"].canonical_field == "country"
    assert props["MediaTypeList"].canonical_field == "media_type"
    # already-working ones must keep mapping
    assert props["Message"].canonical_field == "text"
    assert props["Sentiment"].canonical_field == "sentiment"
    assert props["Permalink"].canonical_field == "url"
    assert props["Retweets"].canonical_field == "shares"
    assert props["Favorites"].canonical_field == "likes"


def test_heuristic_maps_brandwatch_mention_export_title_case():
    # Real Brandwatch "Mention Data Export" (Title Case) column names.
    # Prima del fix "Page Type" non era riconosciuto -> il canale restava vuoto
    # e il file finiva in "da rivedere". Deve mappare a channel.
    headers = [
        "Query Id", "Query Name", "Date", "Title", "Snippet", "Full Text", "Url",
        "Domain", "Sentiment", "Emotion", "Page Type", "Language", "Country Code",
        "Author", "Avatar", "Checked",
    ]
    props = _by_col(propose_mapping(headers, []))
    assert props["Page Type"].canonical_field == "channel"
    assert props["Page Type"].source == "heuristic"
    assert props["Page Type"].confidence == 1.0
    # gli altri campi chiave restano mappati come prima
    assert props["Date"].canonical_field == "published_at"
    assert props["Full Text"].canonical_field == "text"
    assert props["Sentiment"].canonical_field == "sentiment"
    assert props["Author"].canonical_field == "author_handle"


def test_page_type_alias_does_not_swallow_neighbors():
    # Guardia anti-regressione: "page type" NON deve fare falso-positivo fuzzy
    # su colonne vicine. "Media Type" resta media_type; "Post Type" non finisce su channel.
    props = _by_col(propose_mapping(["Media Type", "Post Type"], []))
    assert props["Media Type"].canonical_field == "media_type"
    assert props["Post Type"].canonical_field != "channel"
