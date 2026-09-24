def test_imports_package_and_backend():
    import reptech_ml  # noqa: F401
    from app.metrics.dedup import norm_text

    assert norm_text("  Ciao   @utente  ") == "ciao"
