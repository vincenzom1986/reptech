from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/research_insight"
    cors_origins: str = "http://localhost:5173"
    llm_model: str = "anthropic/claude-sonnet-4-6"
    # Azure AI Foundry: deployment disponibili, id LiteLLM separati da virgola, es.
    # "azure/gpt-4.1,azure_ai/mistral-large". Endpoint e versione li legge LiteLLM dall'ambiente:
    # AZURE_API_BASE + AZURE_API_VERSION (azure/…), AZURE_AI_API_BASE (azure_ai/…).
    azure_models: str = ""  # env AZURE_MODELS
    staging_dir: str = "./.staging"
    app_encryption_key: str | None = None

    # M5 auth / multi-tenancy
    admin_email: str | None = None
    admin_password: str | None = None
    session_cookie_name: str = "ri_session"
    session_ttl_days: int = 7
    session_cookie_secure: bool = False
    app_base_url: str = "http://localhost:5173"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "no-reply@research.insight"
    app_env: str = "dev"  # "dev" | "prod"
    log_level: str = "INFO"  # env LOG_LEVEL
    warmup_enabled: bool = True  # env WARMUP_ENABLED — precalcolo pannelli post import/config/riavvio
    # RepTech — worker di topic modelling (RF-NEWS-OBB-003): modello sentence-transformers per gli
    # embedding, oppure "tfidf" (offline, nessun download: TF-IDF + SVD)
    topic_embedding: str = "paraphrase-multilingual-MiniLM-L12-v2"  # env TOPIC_EMBEDDING
    topic_worker_poll_seconds: float = 10.0  # env TOPIC_WORKER_POLL_SECONDS
    rdi_inline: bool = False  # env RDI_INLINE: il web esegue i giri RDI in un thread (sviluppo, senza worker ML)
    # Fonti automatiche (RSS, GDELT): scheduler in background e accesso a host privati (solo sviluppo)
    sources_scheduler_enabled: bool = False  # env SOURCES_SCHEDULER_ENABLED
    sources_allow_private_hosts: bool = False  # env SOURCES_ALLOW_PRIVATE_HOSTS
    apify_api_token: str | None = None  # env APIFY_API_TOKEN: fonte "apify" (attori social)
    # Conservazione dei dati (RNF-PRIV-OBB-004): job giornaliero che cancella i contenuti scaduti
    retention_scheduler_enabled: bool = False  # env RETENTION_SCHEDULER_ENABLED
    brand_name: str = "Research.Insight"        # env BRAND_NAME: nome del prodotto mostrato nell'interfaccia
    brand_tagline: str = "social & web listening"  # env BRAND_TAGLINE
    # env FEATURE_LISTENING: mostra il selettore dei progetti e le sezioni del vecchio prodotto «listening»
    # (Dati/Dashboard/Temi/Chiedi ai dati/Report). Spento: l'app è solo RepTech, con un unico spazio di lavoro.
    feature_listening: bool = False
    # sicurezza degli accessi (RNF-SEC-OBB-012): blocco dopo N tentativi errati consecutivi
    login_max_attempts: int = 5                    # env LOGIN_MAX_ATTEMPTS
    login_lock_minutes: int = 15                   # env LOGIN_LOCK_MINUTES
    # regole delle password delle utenze locali di amministrazione (RNF-SEC-OBB-003). Con le regole attive
    # il capitolato ammette 20 tentativi: LOGIN_MAX_ATTEMPTS=20; la durata del blocco va concordata con la Banca.
    password_policy_strict: bool = True            # env PASSWORD_POLICY_STRICT
    password_min_length: int = 15                  # env PASSWORD_MIN_LENGTH
    password_history: int = 15                     # env PASSWORD_HISTORY: ultime N password non riutilizzabili
    password_max_age_days: int = 60                # env PASSWORD_MAX_AGE_DAYS
    password_expiry_notice_days: int = 10          # env PASSWORD_EXPIRY_NOTICE_DAYS: preavviso della scadenza
    # accesso federato SAML 2.0 degli utenti della Banca (RNF-ID-OBB-001/002): vedi docs/reptech/servizio.md
    saml_idp_sso_url: str = ""                     # env SAML_IDP_SSO_URL: attiva il login federato
    saml_idp_entity_id: str = ""                   # env SAML_IDP_ENTITY_ID
    saml_idp_cert: str = ""                        # env SAML_IDP_CERT: certificato di firma dell'IdP (PEM)
    saml_sp_entity_id: str = ""                    # env SAML_SP_ENTITY_ID (default: <APP_BASE_URL>/saml)
    saml_acs_url: str = ""                         # env SAML_ACS_URL (default: <APP_BASE_URL>/api/auth/saml/acs)
    saml_email_attribute: str = ""                 # env SAML_EMAIL_ATTRIBUTE: vuoto = NameID
    # banner informativo nella pagina di accesso (RNF-PRIV-OBB-003)
    login_notice_title: str = ""                   # env LOGIN_NOTICE_TITLE
    login_notice_text: str = ""                    # env LOGIN_NOTICE_TEXT (paragrafi separati da riga vuota)
    login_notice_require_accept: bool = False      # env LOGIN_NOTICE_REQUIRE_ACCEPT: accettazione esplicita
    reptech_report_template: str | None = None  # env REPTECH_REPORT_TEMPLATE: JSON del modello PDF

    @property
    def is_prod(self) -> bool:
        return self.app_env.strip().lower() == "prod"

    @property
    def cookie_secure(self) -> bool:
        return self.session_cookie_secure or self.is_prod

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
