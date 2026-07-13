from app.metrics.age import estimate_age, estimate_age_for_author, SOCIAL_CHANNELS


def test_channel_prior_only():
    # solo canale, nessuna keyword → banda del prior, conf = peso base
    assert estimate_age("TikTok", "ciao a tutti") == ("18-24", 0.55)
    assert estimate_age("LinkedIn", "nuovo ruolo") == ("35-44", 0.45)
    assert estimate_age("facebook", "buongiorno") == ("45-54", 0.45)


def test_news_and_unknown_channel_none():
    assert estimate_age("WEB", "articolo di cronaca") == (None, 0.0)
    assert estimate_age(None, "senza canale") == (None, 0.0)
    assert estimate_age("PRINT", "testata") == (None, 0.0)


def test_linguistic_signal_overrides_prior():
    # canale twitter (prior 25-34) ma keyword 'pensione'/'nipoti' → 55+ vince
    band, conf = estimate_age("Twitter", "finalmente in pensione, gioco coi nipoti")
    assert band == "55+" and conf >= 0.5


def test_linguistic_signal_agrees_boosts():
    # tiktok (18-24) + 'maturità' (18-24) concordano → conf più alta del solo prior
    band, conf = estimate_age("TikTok", "ansia da maturità raga")
    assert band == "18-24" and conf > 0.55


def test_no_signal_none():
    # canale news + nessuna keyword → None
    assert estimate_age("WEB", "nessun segnale utile qui") == (None, 0.0)


def test_estimate_for_author_dominant_channel_and_pooled_text():
    rows = [("Instagram", "foto vacanza"), ("Instagram", "mutuo appena preso"), ("WEB", "")]
    band, conf = estimate_age_for_author(rows)
    # canale dominante Instagram (25-34) + 'mutuo' (25-34) → 25-34
    assert band == "25-34" and conf > 0.0


def test_social_channels_set():
    assert "tiktok" in SOCIAL_CHANNELS and "linkedin" in SOCIAL_CHANNELS
    assert "web" not in SOCIAL_CHANNELS


def test_estimate_for_author_accepts_one_shot_iterator():
    # generator one-shot: senza materializzazione la 2a iterazione sarebbe vuota
    gen = (x for x in [("Instagram", "foto"), ("Instagram", "mutuo appena preso")])
    band, conf = estimate_age_for_author(gen)
    # 'mutuo' (25-34) deve contribuire → conf da voto keyword > 0.45 (solo prior)
    assert band == "25-34" and conf > 0.45
