"""Process configuration from environment variables (.env in docker compose)."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://dp:dp@localhost:5432/dp"
    secret_key: str = "change-me"  # signs admin tokens
    admin_password: str | None = None  # creates the admin account on first start
    run_scheduler: bool = True
    # false = no admin API at all (routes not mounted). Use `dp-admin` inside the container meanwhile.
    admin_enabled: bool = True
    # Browser origins allowed to call the API (the GitHub Pages site), comma separated.
    # Same-origin use (Caddy serving the SPA, Vite proxy) needs nothing here.
    cors_origins: str = ""

    # Rebuild of the static GitHub Pages site when a digest day finishes (workflow_dispatch).
    pages_dispatch_token: str = ""  # fine-grained PAT: Actions read/write on the repo
    pages_repo: str = "gnust-company/daily_papers_digest"
    pages_workflow: str = "publish-pages.yml"
    pages_ref: str = "main"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]


def load() -> Config:
    return Config()
