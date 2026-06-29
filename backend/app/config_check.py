def validate_runtime_config(settings) -> None:
    """Fail-fast in prod: rifiuta l'avvio se i segreti necessari mancano."""
    if not settings.is_prod:
        return
    missing = []
    if not settings.app_encryption_key:
        missing.append("APP_ENCRYPTION_KEY (in prod la chiave Fernet va via env, niente fallback su file)")
    if not settings.smtp_host:
        missing.append("SMTP_HOST (in prod i dev_link sono soppressi: serve SMTP per verify/reset/invito)")
    if missing:
        raise RuntimeError("Config di produzione incompleta:\n- " + "\n- ".join(missing))
