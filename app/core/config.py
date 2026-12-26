from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # App
    app_name: str = "ContextFlow"
    app_env: str = "development"
    debug: bool = True

    # Database (PostgreSQL + pgvector)
    database_url: str
    embedding_dimension: int = 1536

    # LLM & Embeddings (openai | gemini | ollama)
    embedding_provider: str = ""
    embedding_model: str = ""
    llm_provider: str = ""
    llm_model: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"

    # Auth (JWT)
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Chunking & Retrieval defaults
    chunk_size: int = 800
    chunk_overlap: int = 150
    top_k: int = 5

    # Storage
    upload_dir: str = "data/uploads"
    max_upload_size_mb: int = 20

    # Read from .env and ignore extra keys we haven't wired up yet (like LLM/JWT keys)
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
