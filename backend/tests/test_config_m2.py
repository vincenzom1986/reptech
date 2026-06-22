from app.config import Settings


def test_settings_have_llm_and_staging_defaults():
    s = Settings()
    assert s.llm_model
    assert "/" in s.llm_model  # provider/model form per LiteLLM
    assert s.staging_dir
