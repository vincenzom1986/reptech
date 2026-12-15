def validate_runtime_config(settings) -> None:
    """Fail-fast in prod: rifiuta l'avvio se i segreti necessari mancano."""
    if not settings.is_prod:
        return
    missing = []
    if not settings.app_encryption_key:
        missing.append("APP_ENCRYPTION_KEY (in prod la chiave Fernet va via env, niente fallback su file)")
    # SMTP_HOST non è più obbligatorio: la posta si configura anche da Amministrazione › Posta in uscita;
    # senza alcun server, in produzione l'invio fallisce con un messaggio chiaro (email/org_config.py).
    if missing:
        raise RuntimeError("Config di produzione incompleta:\n- " + "\n- ".join(missing))
