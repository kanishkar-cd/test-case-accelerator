from functools import lru_cache
from pathlib import Path

from pydantic import Field, PostgresDsn, RedisDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        validate_default=True,
    )

    app_name: str = "Test Case Accelerator"
    app_version: str = "0.1.0"
    debug: bool = False
    database_url: PostgresDsn = Field(
        default=(
            "postgresql+psycopg://postgres:postgres@localhost:5432/"
            "test_case_accelerator"
        )
    )
    redis_url: RedisDsn = Field(default="redis://localhost:6379/0")
    groq_api_key: SecretStr | None = Field(default=None, repr=False)
    groq_model: str = Field(default="openai/gpt-oss-20b", min_length=1)
    code_understanding_max_file_characters: int = Field(default=2_500, gt=0)
    code_understanding_max_total_characters: int = Field(default=10_000, gt=0)
    test_verification_max_provider_attempts: int = Field(default=3, ge=1, le=5)
    test_verification_retry_base_delay: float = Field(default=0.25, ge=0)
    test_verification_max_retry_delay: float = Field(default=2.0, ge=0)
    storage_root: Path = Field(default=Path("storage/projects"))
    max_upload_size_bytes: int = Field(default=104_857_600, gt=0)
    max_zip_entries: int = Field(default=10_000, gt=0)
    max_zip_total_uncompressed_size_bytes: int = Field(
        default=1_073_741_824,
        gt=0,
    )
    max_zip_file_uncompressed_size_bytes: int = Field(
        default=104_857_600,
        gt=0,
    )
    max_zip_compression_ratio: float = Field(default=100.0, gt=0)
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://localhost:5173",
        ]
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
