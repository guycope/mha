"""MHA RP Chatbot - Configuration"""
from pydantic_settings import BaseSettings
from typing import Optional
import secrets
import warnings


class Settings(BaseSettings):
    # LLM
    litellm_model: str = "openrouter/google/gemma-4-31b-it:free"
    embedding_provider: str = "openrouter"  # Options: openai, local, openrouter
    embedding_model: str = "openrouter/nvidia/nemotron-3-embed-1b:free"
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    open_router_api_key: Optional[str] = None

    # Database
    database_url: str = "postgresql+asyncpg://mha:mha@localhost:5432/mha"

    # Qdrant
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333

    # App
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    secret_key: Optional[str] = None

    # Memory
    memory_top_k: int = 10  # Number of memories to retrieve per query (increased from 5)
    memory_relevance_threshold: float = 0.6  # Lowered from 0.7 to get more relevant memories

    class Config:
        env_file = ".env"
        extra = "ignore"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Generate secure random secret if not provided
        if not self.secret_key:
            self.secret_key = secrets.token_urlsafe(64)
            warnings.warn(
                "SECURITY WARNING: No SECRET_KEY environment variable set. "
                "Generated a random secret for this session. "
                "All existing JWT tokens will be invalidated on restart. "
                "Set SECRET_KEY in your .env file for production use.",
                UserWarning,
                stacklevel=2
            )


settings = Settings()
