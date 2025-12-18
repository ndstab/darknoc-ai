"""Configuration management using environment variables."""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # API Settings
    api_title: str = "Dark NOC - AI Layer"
    api_version: str = "0.1.0"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    
    # Logging
    log_level: str = "INFO"
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    # Detection Settings
    deduplication_window_minutes: int = 5
    
    # Correlation Settings
    correlation_window_minutes: int = 10
    
    # Embedding/ML Settings
    use_embeddings: bool = True  # Enable ML-based grouping
    embedding_threshold: float = 0.80  # Minimum similarity for embedding-based grouping (0-1)
    embedding_model: str = "all-MiniLM-L6-v2"  # Sentence transformer model name
    
    # Group Finalization Settings
    finalization_inactivity_minutes: int = 15  # Time without new alerts before finalization
    max_group_size: int = 5  # Maximum alerts in a group before auto-finalization
    min_group_size_for_finalization: int = 1  # Minimum alerts required for finalization
    
    # Data Source (default to synthetic alerts CSV)
    data_file_path: str = "data/synthetic-alerts-1765991868096.csv"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


# Global settings instance
settings = Settings()

