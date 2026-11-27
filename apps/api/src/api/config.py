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

    # Seed accounts, created by migration 0002 (seed files are read relative to the working directory)
    seed_dir: str = "seed"
    seed_admin_name: str = "Admin"
    seed_admin_email: str = "admin@example.com"
    seed_admin_password: str = "admin12345"
    seed_student_password: str = "student123"

    # The course catalogue (courses.csv) and institute rules (rules.json), loaded by migration 0004.
    # They are the roadmap engine's own seed files, so there is one copy of each.
    catalogue_dir: str = "../recommendation-model-v1/seed"


@lru_cache
def get_settings() -> Settings:
    return Settings()
