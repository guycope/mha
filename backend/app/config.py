"""MHA RP Chatbot - Configuration"""
from pydantic_settings import BaseSettings
from typing import Optional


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
    secret_key: str = "change-me-in-production"

    # Memory
    memory_top_k: int = 5  # Number of memories to retrieve per query
    memory_relevance_threshold: float = 0.7

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
