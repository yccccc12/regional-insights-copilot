from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str
    dashscope_api_key: str
    qwen_base_url: str
    qwen_model: str
    # Supabase Auth: where login tokens are issued and their public keys are published.
    supabase_url: str = "http://127.0.0.1:58421"
    jwt_audience: str = "authenticated"
    # Browser origins allowed to call the API (the Next.js app). JSON list in the environment.
    frontend_origins: list[str] = ["http://127.0.0.1:3000", "http://localhost:3000"]
    # Agent runs at once, per process. Each holds a thread for up to 90 seconds.
    max_concurrent_runs: int = 8
    # Langfuse tracing is off unless both keys are set.
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_base_url: str = "https://cloud.langfuse.com"
    # Keeps local test traces out of production dashboards.
    langfuse_environment: str = "development"

@lru_cache
def get_settings() -> Settings:
    return Settings()

