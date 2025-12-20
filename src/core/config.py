"""Configuration management using environment variables."""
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
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


settings = Settings()

