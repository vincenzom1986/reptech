from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/research_insight"
    cors_origins: str = "http://localhost:5173"
    llm_model: str = "anthropic/claude-sonnet-4-6"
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

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
