from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str
    dashscope_api_key: str
    qwen_base_url: str
    qwen_model: str

@lru_cache
def get_settings() -> Settings:
    return Settings()

