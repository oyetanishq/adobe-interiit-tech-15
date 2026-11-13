from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    host: str = "0.0.0.0"
    port: int = 8080
    reload: bool = False
    cors_origins: list[str] = ["http://localhost:5173"]

    # Defaults match docker-compose.yml (127.0.0.1, not localhost, so ::1 can't hit another local server)
    database_url: str = "postgresql://buddy:buddy@127.0.0.1:5432/buddy"
    redis_url: str = "redis://127.0.0.1:6379/0"
    session_ttl_seconds: int = 7 * 24 * 3600
    cookie_secure: bool = False  # true once served over https


@lru_cache
def get_settings() -> Settings:
    return Settings()
