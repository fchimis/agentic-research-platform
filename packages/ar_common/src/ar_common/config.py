"""Central, typed configuration shared by every service (pydantic-settings).

Models are served locally by Ollama — fully open-source, no external LLM APIs.
"""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Ollama (local, open-source models) ---
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "llama3.2"  # 3B — fast on CPU; override to llama3.1 for stronger reasoning
    vision_model: str = "llava"
    embed_model: str = "nomic-embed-text"

    # --- Agent service URLs (overridden per environment / docker network) ---
    research_agent_url: str = "http://localhost:8001"
    critic_agent_url: str = "http://localhost:8002"
    summariser_agent_url: str = "http://localhost:8003"
    multimodal_agent_url: str = "http://localhost:8004"
    gateway_port: int = 8000

    # --- Postgres (LangGraph checkpointer + storage) ---
    postgres_url: str = "postgresql://postgres:postgres@localhost:5432/arp"

    # --- Workflow controls ---
    max_revisions: int = 1
    confidence_threshold: float = 0.65
    web_results: int = 5

    # --- Vector DB / knowledge ---
    vector_dir: str = "/data/chroma"
    knowledge_dir: str = "/data/knowledge"

    # --- Observability (Langfuse + OTel). Empty keys => tracing disabled gracefully. ---
    langfuse_host: str = "http://localhost:3000"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    otel_exporter_otlp_endpoint: str = ""  # e.g. http://localhost:3000/api/public/otel
    service_name: str = "agentic-research-platform"


settings = Settings()
