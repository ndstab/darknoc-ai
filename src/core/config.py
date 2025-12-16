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
    
    # Data Source (default to new normalized CSV)
    data_file_path: str = "data/synthetic_alarms_normalized_1765818736160.csv"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


# Global settings instance
settings = Settings()

