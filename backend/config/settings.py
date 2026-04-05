"""
LeadGen SaaS - Configuration Settings
Centralized configuration management using Pydantic Settings
"""

import os
from functools import lru_cache
from typing import Optional, List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with environment variable support."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application Info
    APP_NAME: str = Field(default="LeadGen Pro", description="Application name")
    APP_VERSION: str = Field(default="1.0.0", description="Application version")
    DEBUG: bool = Field(default=False, description="Debug mode")
    LOG_LEVEL: str = Field(default="INFO", description="Logging level")

    # API Configuration
    API_HOST: str = Field(default="0.0.0.0", description="API host")
    API_PORT: int = Field(default=8000, description="API port")
    API_WORKERS: int = Field(default=4, description="Number of API workers")

    # Security
    SECRET_KEY: str = Field(
        default="your-secret-key-change-this",
        description="Secret key for JWT signing",
    )
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=60, description="Access token expiration in minutes"
    )
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(
        default=7, description="Refresh token expiration in days"
    )

    # Rate Limiting
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = Field(
        default=30, description="Rate limit requests per minute"
    )
    RATE_LIMIT_BURST: int = Field(
        default=10, description="Rate limit burst allowance"
    )

    # SerpApi Configuration
    SERPAPI_KEY: str = Field(
        default="", description="SerpApi API key for Google Maps scraping"
    )

    # Firecrawl Configuration
    FIRECRAWL_KEY: str = Field(
        default="", description="Firecrawl API key for website scraping"
    )

    # OpenRouter Configuration
    OPENROUTER_API_KEY: str = Field(
        default="", description="OpenRouter API key for AI intelligence"
    )
    OPENROUTER_MODEL: str = Field(
        default="openai/gpt-4o-mini", description="OpenRouter model to use"
    )

    # Supabase Configuration
    SUPABASE_URL: str = Field(default="", description="Supabase project URL")
    SUPABASE_ANON_KEY: str = Field(
        default="", description="Supabase anonymous/public key"
    )
    SUPABASE_SERVICE_ROLE_KEY: str = Field(
        default="", description="Supabase service role key (for admin operations)"
    )

    # Redis Configuration (Celery Broker)
    REDIS_URL: str = Field(
        default="redis://localhost:6379/0", description="Redis connection URL"
    )

    # Celery Configuration
    CELERY_WORKER_CONCURRENCY: int = Field(
        default=4, description="Number of Celery worker processes"
    )
    CELERY_TASK_TIME_LIMIT: int = Field(
        default=1800, description="Hard time limit for Celery tasks (seconds)"
    )
    CELERY_TASK_SOFT_TIME_LIMIT: int = Field(
        default=1500, description="Soft time limit for Celery tasks (seconds)"
    )

    # File Storage
    MAX_FILE_SIZE_MB: int = Field(
        default=50, description="Maximum file size in MB"
    )
    EXPORTS_BUCKET: str = Field(
        default="exports", description="Supabase storage bucket for exports"
    )

    # Scraping Configuration
    MAX_WEBSITES_PER_JOB: int = Field(
        default=1000, description="Maximum websites to scrape per job"
    )
    SCRAPE_TIMEOUT_SECONDS: int = Field(
        default=30, description="Timeout for website scraping"
    )
    MAX_RETRIES: int = Field(
        default=3, description="Maximum retries for failed operations"
    )
    RETRY_DELAY_SECONDS: int = Field(
        default=2, description="Delay between retries (seconds)"
    )

    # Lead Scoring Configuration
    SCORE_NO_WEBSITE: int = Field(
        default=95, description="Score for businesses without websites"
    )
    SCORE_OUTDATED_WEBSITE: int = Field(
        default=80, description="Score for outdated websites"
    )
    SCORE_MOBILE_UNFRIENDLY: int = Field(
        default=75, description="Score for mobile-unfriendly websites"
    )
    SCORE_DEFAULT: int = Field(
        default=50, description="Default lead score"
    )

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Validate log level is one of the allowed values."""
        allowed = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {allowed}")
        return v.upper()

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, v: str, info) -> str:
        """Warn if using default secret key in production."""
        if v == "your-secret-key-change-this" and not info.data.get("DEBUG", False):
            import warnings
            warnings.warn(
                "Using default SECRET_KEY in production is insecure! "
                "Please set a strong secret key.",
                RuntimeWarning,
            )
        return v

    @property
    def supabase_service_key(self) -> str:
        """Get the appropriate Supabase key based on context."""
        return self.SUPABASE_SERVICE_ROLE_KEY or self.SUPABASE_ANON_KEY

    @property
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return not self.DEBUG

    @property
    def celery_broker_url(self) -> str:
        """Get Celery broker URL."""
        return self.REDIS_URL

    @property
    def celery_result_backend(self) -> str:
        """Get Celery result backend URL."""
        return self.REDIS_URL


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Global settings instance
settings = get_settings()
