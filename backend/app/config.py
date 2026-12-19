"""All settings in one place. Values come from environment variables or a .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Language model
    llm_backend: Literal["rules", "ollama", "watsonx", "openai"] = "rules"
    llm_model: str = "granite3.3:8b"
    llm_temperature: float = 0.0
    llm_timeout_s: float = 120.0
    ollama_url: str = "http://localhost:11434"
    openai_base_url: str = ""
    openai_api_key: str = ""
    watsonx_url: str = "https://us-south.ml.cloud.ibm.com"
    watsonx_api_key: str = ""
    watsonx_project_id: str = ""
    watsonx_model: str = "ibm/granite-3-3-8b-instruct"

    # Embeddings
    embed_backend: Literal["sentence_transformers", "hash"] = "sentence_transformers"
    embed_model: str = "ibm-granite/granite-embedding-30m-english"

    # Retrieval and checking
    retrieval_mode: Literal["vector", "hybrid"] = "hybrid"
    top_k_law: int = 4
    top_k_doc: int = 4
    prompt_version: str = "checker_v2"
    max_concurrency: int = 4

    # Storage
    data_dir: Path = REPO_DIR / "data"
    prompts_dir: Path = BACKEND_DIR / "prompts"
    eval_dir: Path = REPO_DIR / "eval"
    db_path: Path = BACKEND_DIR / "storage" / "privacylens.db"
    chroma_path: Path = BACKEND_DIR / "storage" / "chroma"
    upload_dir: Path = BACKEND_DIR / "storage" / "uploads"
    max_upload_mb: int = 10
    retention_hours: int = 24

    # API
    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    rate_limit_per_minute: int = 30

    @property
    def model_label(self) -> str:
        if self.llm_backend == "rules":
            return "rules-baseline (no LLM)"
        if self.llm_backend == "watsonx":
            return f"watsonx:{self.watsonx_model}"
        return f"{self.llm_backend}:{self.llm_model}"

    def resolve(self, p: Path) -> Path:
        """Relative paths are taken relative to the backend folder."""
        return p if p.is_absolute() else BACKEND_DIR / p


@lru_cache
def get_settings() -> Settings:
    return Settings()
