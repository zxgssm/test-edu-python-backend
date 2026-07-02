from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "edu-sales-assistant-api"
    database_url: str = "sqlite:///data/app.db"
    cors_origins: list[str] = ["*"]
    wx_appid: str = ""
    wx_secret: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="EDU_",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
