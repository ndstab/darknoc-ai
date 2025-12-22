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
    
    # LLM/RCA Settings
    rca_provider: str = "ollama"  # Options: "openai", "huggingface", "ollama", "mock"
    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-4o-mini"  # or "gpt-4", "gpt-3.5-turbo"
    # HuggingFace: Free token available at https://huggingface.co/settings/tokens
    # Token is optional but recommended for better rate limits
    huggingface_api_token: Optional[str] = None
    # Free models that work well for RCA (no token needed for basic usage, but recommended)
    # Options: "google/flan-t5-large", "bigscience/bloom-560m", "gpt2" (simple but works)
    # For better quality: "mistralai/Mistral-7B-Instruct-v0.2" (may need token)
    huggingface_model: str = "google/flan-t5-large"  # Free via Inference API, reliable text-generation
    use_local_model: bool = False  # Use local HuggingFace model instead of API
    # Ollama: Local LLM via Ollama API (default: http://localhost:11434)
    ollama_base_url: str = "http://localhost:11434"  # Ollama API base URL
    ollama_model: str = "llama3"  # Model name (e.g., "llama3", "llama3:8b", "mistral", etc.)  
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


settings = Settings()

