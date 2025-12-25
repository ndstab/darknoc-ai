"""Configuration management using environment variables."""
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    api_title: str = "Dark NOC - AI Layer"
    api_version: str = "0.1.0"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    
    log_level: str = "INFO"
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    use_embeddings: bool = True  
    embedding_threshold: float = 0.75  
    embedding_model: str = "all-MiniLM-L6-v2"  
    
    finalization_inactivity_minutes: int = 15  
    max_group_size: int = 10  
    min_group_size_for_finalization: int = 1  
    
    rules_file_path: str = "config/rules.yaml"
    
    # Neo4j Settings
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_pass: str = "password"
    
    # LLM/RCA Settings
    rca_provider: str = "ollama"  # Options: "ollama", "mock"
    # Ollama: Local LLM via Ollama API (default: http://localhost:11434)
    ollama_base_url: str = "http://localhost:11434"  # Ollama API base URL
    ollama_model: str = "llama3"  # Model name (e.g., "llama3", "llama3:8b", "mistral", etc.)  
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"  # Ignore extra environment variables (e.g., old OpenAI/HuggingFace settings)


settings = Settings()

