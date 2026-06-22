from app.ingest.fingerprint import fingerprint, normalize_header


def test_normalize_header_lowercases_and_strips_punctuation():
    assert normalize_header("  Author Name! ") == "author name"
    assert normalize_header("Author_Handle") == "author handle"


def test_fingerprint_is_order_independent():
    a = fingerprint(["Author", "Message", "Likes"])
    b = fingerprint(["Likes", "Author", "Message"])
    assert a == b


def test_fingerprint_changes_with_different_headers():
    a = fingerprint(["Author", "Message"])
    b = fingerprint(["Author", "Message", "Sentiment"])
    assert a != b


def test_fingerprint_is_stable_hex():
    fp = fingerprint(["Author", "Message"])
    assert isinstance(fp, str) and len(fp) == 40
