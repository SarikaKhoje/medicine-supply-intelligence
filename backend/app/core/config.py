from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "MediSync AI"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # Security
    JWT_SECRET_KEY: str = "medisync-dev-secret-key-change-in-production-9f8a7b6c5d4e3f2a"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # Database
    DATABASE_URL: str = "sqlite:///./medisync.db"

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Rate Limiting
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 180
    AUTH_RATE_LIMIT_PER_MINUTE: int = 20

    # ML & Simulation
    MODEL_ARTIFACTS_DIR: str = "./artifacts"
    RANDOM_SEED: int = 42

    # Optional server-side LLM enhancement
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS_ORIGINS into a clean origin list."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def normalized_database_url(self) -> str:
        """Normalize postgres:// / postgresql:// URIs to use the psycopg2 driver."""
        url = self.DATABASE_URL
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg2://", 1)
        elif url.startswith("postgresql://") and "+psycopg2" not in url:
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return url

    @property
    def artifacts_path(self) -> Path:
        """Return resolved model artifacts directory, creating it if absent."""
        path = Path(self.MODEL_ARTIFACTS_DIR)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def validate_production_secrets(self) -> None:
        """Fail fast if a weak or default JWT secret is configured in production."""
        default_dev = "medisync-dev-secret-key-change-in-production-9f8a7b6c5d4e3f2a"
        if self.ENVIRONMENT.lower() == "production":
            if self.JWT_SECRET_KEY == default_dev or "change-this" in self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
                raise RuntimeError(
                    "Insecure JWT_SECRET_KEY configured for production. Set a >=32-char random secret via environment."
                )


@lru_cache()
def get_settings() -> Settings:
    """Return cached application Settings singleton."""
    return Settings()
