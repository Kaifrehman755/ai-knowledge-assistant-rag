import os
from typing import List, Union
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import AnyHttpUrl, field_validator

class Settings(BaseSettings):
    # API prefix and configurations
    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "AI-Powered Knowledge Assistant using RAG"
    ENVIRONMENT: str = "development"

    # CORS configuration - parse lists or allow all by default
    BACKEND_CORS_ORIGINS: Union[List[str], str] = ["*"]

    @field_validator("BACKEND_CORS_ORIGINS")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> Union[List[str], str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, (list, str)):
            return v
        raise ValueError(v)

    # Gemini configuration
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-1.5-flash"

    # MongoDB Configuration
    MONGODB_URI: str = "mongodb://localhost:27017/rag_database"

    # Ingestion / Document upload Configurations
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10 MB limit by default
    UPLOAD_DIR: str = "uploads"
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 50

    # RAG pipeline configs
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    FAISS_INDEX_PATH: str = "data/faiss_index"
    TOP_K: int = 4
    RELEVANCE_THRESHOLD: float = 0.35

    # n8n Webhook Configuration
    N8N_WEBHOOK_URL: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

settings = Settings()
