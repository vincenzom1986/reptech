from app.ingest.source_detect import detect_source_tool

BW_EXPORT = ["", "Date", "Title", "Snippet", "Full Text", "Url", "Domain", "Sentiment",
             "Page Type", "Language", "Country Code", "Author"]
BW_API = ["url", "date", "snippet", "pageType", "pageTypeName", "queryName", "resourceId", "reachEstimate"]
SPRINKLR = ["UniversalMessageId", "SocialNetwork", "SenderScreenName", "Sender Followers Count",
            "Message", "CreatedTime", "Sentiment", "Permalink", "MediaTypeList"]
APIFY_TIKTOK = ["id", "text", "diggCount", "playCount", "createTimeISO", "webVideoUrl",
                "authorMeta.name", "authorMeta.fans", "searchQuery"]
APIFY_LINKEDIN = ["id", "type", "content", "commentary", "postedAt.date", "actor.name",
                  "author.linkedinUrl", "engagement.likes", "shareUrn"]


def test_detects_brandwatch_export_and_api():
    assert detect_source_tool(BW_EXPORT) == "brandwatch"
    assert detect_source_tool(BW_API) == "brandwatch"


def test_detects_sprinklr_conversation_stream():
    assert detect_source_tool(SPRINKLR) == "sprinklr"


def test_detects_apify_tiktok_and_linkedin():
    assert detect_source_tool(APIFY_TIKTOK) == "apify"
    assert detect_source_tool(APIFY_LINKEDIN) == "apify"


def test_generic_or_ambiguous_headers_give_none():
    assert detect_source_tool(["Author", "Message", "Likes", "Date"]) is None
    assert detect_source_tool(["Snippet", "Permalink"]) is None  # one hit each: below threshold
    assert detect_source_tool(["Snippet", "Page Type", "Permalink", "SocialNetwork"]) is None  # tie
    assert detect_source_tool([]) is None
    assert detect_source_tool([None, 3, "Page Type", "Query Name"]) == "brandwatch"
