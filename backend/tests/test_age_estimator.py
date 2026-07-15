from app.ai.age_estimator import LiteLLMAgeEstimator, FakeAgeEstimator, _BANDS


def test_parse_valid():
    out = '[{"band":"18-24","confidence":0.7},{"band":"55+","confidence":1.5}]'
    r = LiteLLMAgeEstimator._parse(out, 2)
    assert r == [{"band": "18-24", "confidence": 0.7}, {"band": "55+", "confidence": 1.0}]  # conf clamp


def test_parse_band_out_of_set_rejects_batch():
    assert LiteLLMAgeEstimator._parse('[{"band":"99-100","confidence":0.5}]', 1) is None


def test_parse_len_mismatch_and_garbage():
    assert LiteLLMAgeEstimator._parse('[{"band":"18-24","confidence":0.5}]', 2) is None
    assert LiteLLMAgeEstimator._parse('non-json', 1) is None
    assert LiteLLMAgeEstimator._parse('', 1) is None


def test_fake():
    f = FakeAgeEstimator(band="25-34", confidence=0.8)
    assert f.estimate([{"channel": "x", "text": "t"}] * 3) == [{"band": "25-34", "confidence": 0.8}] * 3
    assert FakeAgeEstimator(fail=True).estimate([{"channel": "x", "text": "t"}]) is None


def test_bands_constant():
    assert _BANDS == ["18-24", "25-34", "35-44", "45-54", "55+"]


def test_parse_ignores_trailing_bracket_text():
    # testo con parentesi DOPO l'array valido → deve comunque parsare l'array (non scartarlo)
    out = 'Stime: [{"band":"18-24","confidence":0.7}]\nNota: storico [approssimativo].'
    r = LiteLLMAgeEstimator._parse(out, 1)
    assert r == [{"band": "18-24", "confidence": 0.7}]
