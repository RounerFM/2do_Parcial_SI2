from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List
import os


class Settings(BaseSettings):
    # ─── App General ─────────────────────────────────────────────────
    APP_NAME: str = "Plataforma de Emergencias Vehiculares"
    APP_ENV: str = "development"          # development | production
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    APP_HOST: str = "localhost"

    # ─── Base de datos ────────────────────────────────────────────────
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "password"
    DB_HOST: str = "localhost"
    DB_PORT: str = "5432"
    DB_NAME: str = "emergencias_vehiculares"

    @property
    def DATABASE_URL(self) -> str:
        return (
            f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    # ─── Redis ───────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"

    # ─── JWT ─────────────────────────────────────────────────────────
    SECRET_KEY: str = "cambia_esto"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # ─── CORS ────────────────────────────────────────────────────────
    # Lista separada por comas en el .env:
    # CORS_ORIGINS=http://localhost:4200,http://185.214.134.23:4200
    CORS_ORIGINS: str = "http://localhost:4200,http://127.0.0.1:4200"

    @property
    def CORS_ORIGINS_LIST(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    # ─── Logging ─────────────────────────────────────────────────────
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"              # json | text

    # ─── IA (OpenRouter) ─────────────────────────────────────────────
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL_NAME: str = "meta-llama/llama-3-8b-instruct"

    # ─── Transcripción (Whisper Local) ───────────────────────────────
    WHISPER_MODEL_SIZE: str = "tiny"
    WHISPER_DEVICE: str = "cpu"
    WHISPER_COMPUTE_TYPE: str = "int8"

    # ─── Stripe ──────────────────────────────────────────────────────
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""

    # ─── Mock Payment Gateway ────────────────────────────────────────
    USE_MOCK_PAYMENT: bool = True         # True = usa mock, False = usa Stripe

    # ─── Multi-Tenant ────────────────────────────────────────────────
    DEFAULT_TENANT_SLUG: str = "default"

    # ─── Pydantic v2 config ──────────────────────────────────────────
    _base_dir = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    )
    model_config = SettingsConfigDict(
        env_file=os.path.join(_base_dir, "backend", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
