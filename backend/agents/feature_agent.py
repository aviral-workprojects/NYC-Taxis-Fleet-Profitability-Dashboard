"""
Configuration settings for Taxi Fleet Profitability Dashboard
"""
import os
from pathlib import Path
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """Application settings with environment variable support"""
    
    # Application
    APP_NAME: str = "Taxi Fleet Profitability Dashboard"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    
    # API Settings
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    API_RELOAD: bool = True
    
    # Redis
    REDIS_URL: str = "redis://localhost:6379"
    
    # Celery
    CELERY_BROKER: str = "redis://localhost:6379"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379"
    CELERY_WORKER_CONCURRENCY: int = 2
    CELERY_TASK_TIME_LIMIT: int = 1800  # 30 minutes
    CELERY_TASK_SOFT_TIME_LIMIT: int = 1500  # 25 minutes
    
    # Database (Optional)
    DATABASE_URL: Optional[str] = None
    
    # Anthropic API
    ANTHROPIC_API_KEY: Optional[str] = None
    ANTHROPIC_MODEL: str = "claude-sonnet-4-20250514"
    
    # Data Processing
    TLC_BASE_URL: str = "https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page"
    TLC_DATA_URL: str = "https://d37ci6vzurychx.cloudfront.net/trip-data/"
    DATA_RETENTION_MONTHS: int = 12
    MAX_BATCH_SIZE: int = 1000000
    
    # ML Model Settings
    MODEL_TEST_SIZE: float = 0.3
    MODEL_RANDOM_STATE: int = 42
    MODEL_ACCURACY_THRESHOLD: float = 0.05  # 5% acceptable drop
    
    # Cache Settings
    DASHBOARD_CACHE_TTL: int = 3600  # 1 hour
    PREDICTIONS_CACHE_TTL: int = 7200  # 2 hours
    
    # File Paths
    BASE_DIR: Path = Path(__file__).parent.parent
    DATA_DIR: Path = BASE_DIR / "backend" / "data"
    MODELS_DIR: Path = BASE_DIR / "backend" / "models"
    LOGS_DIR: Path = BASE_DIR / "backend" / "logs"
    
    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    # CORS
    CORS_ORIGINS: list = ["*"]  # In production, specify exact origins
    
    # Feature Flags
    ENABLE_AUTO_UPDATES: bool = False
    ENABLE_EMAIL_NOTIFICATIONS: bool = False
    ENABLE_SLACK_NOTIFICATIONS: bool = False
    ENABLE_MODEL_VERSIONING: bool = True
    ENABLE_PERFORMANCE_MONITORING: bool = True
    USE_MOCK_DATA: bool = False
    SKIP_DOWNLOADS: bool = False
    
    # Monitoring
    FLOWER_PORT: int = 5555
    
    # Email (Optional)
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    NOTIFICATION_EMAIL: Optional[str] = None
    
    # Slack (Optional)
    SLACK_WEBHOOK_URL: Optional[str] = None
    
    # AWS (Optional for production)
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_S3_BUCKET: Optional[str] = None
    AWS_REGION: str = "us-east-1"
    
    # Security
    JWT_SECRET_KEY: Optional[str] = None
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = 24
    RATE_LIMIT_PER_MINUTE: int = 60
    
    class Config:
        env_file = ".env"
        case_sensitive = True
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Create directories if they don't exist
        self.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.MODELS_DIR.mkdir(parents=True, exist_ok=True)
        self.LOGS_DIR.mkdir(parents=True, exist_ok=True)
        (self.DATA_DIR / "raw").mkdir(exist_ok=True)
        (self.DATA_DIR / "processed").mkdir(exist_ok=True)
        (self.DATA_DIR / "geojson").mkdir(exist_ok=True)


# Global settings instance
settings = Settings()


# Celery configuration for use in celery_config.py
class CeleryConfig:
    broker_url = settings.CELERY_BROKER
    result_backend = settings.CELERY_RESULT_BACKEND
    task_serializer = 'json'
    accept_content = ['json']
    result_serializer = 'json'
    timezone = 'America/New_York'
    enable_utc = True
    task_track_started = True
    task_time_limit = settings.CELERY_TASK_TIME_LIMIT
    task_soft_time_limit = settings.CELERY_TASK_SOFT_TIME_LIMIT
    worker_prefetch_multiplier = 1
    worker_max_tasks_per_child = 50
    result_expires = 3600
    result_persistent = True
    broker_connection_retry_on_startup = True


# Logging configuration
def setup_logging():
    """Setup application logging"""
    import logging
    from logging.handlers import RotatingFileHandler
    
    # Create formatters
    formatter = logging.Formatter(settings.LOG_FORMAT)
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(settings.LOG_LEVEL)
    
    # File handler
    log_file = settings.LOGS_DIR / "app.log"
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(settings.LOG_LEVEL)
    
    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(settings.LOG_LEVEL)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)
    
    # Suppress noisy loggers
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("anthropic").setLevel(logging.WARNING)
    
    return root_logger


# Model configuration
MODEL_CONFIGS = {
    'xgboost': {
        'n_estimators': 100,
        'max_depth': 6,
        'learning_rate': 0.1,
        'random_state': settings.MODEL_RANDOM_STATE,
        'n_jobs': -1
    },
    'random_forest': {
        'n_estimators': 100,
        'max_depth': 12,
        'random_state': settings.MODEL_RANDOM_STATE,
        'n_jobs': -1
    },
    'lightgbm': {
        'n_estimators': 100,
        'max_depth': 7,
        'num_leaves': 31,
        'random_state': settings.MODEL_RANDOM_STATE,
        'n_jobs': -1,
        'verbose': -1
    }
}


# Data cleaning configuration
CLEANING_CONFIG = {
    'outlier_threshold': 0.99,
    'null_strategy': 'drop',
    'duplicate_check': True,
    'fare_min': 2.50,
    'fare_max': 500.0,
    'duration_min_minutes': 1,
    'duration_max_minutes': 480,
    'distance_max_miles': 100
}


# NYC Taxi Zones (sample mapping)
NYC_ZONES = {
    132: {'name': 'JFK Airport', 'borough': 'Queens'},
    138: {'name': 'LaGuardia Airport', 'borough': 'Queens'},
    237: {'name': 'Upper East Side South', 'borough': 'Manhattan'},
    161: {'name': 'Midtown Center', 'borough': 'Manhattan'},
    186: {'name': 'Penn Station/Madison Sq West', 'borough': 'Manhattan'},
    79: {'name': 'East Village', 'borough': 'Manhattan'},
    # Add more as needed
}


# API Rate Limiting
RATE_LIMIT_CONFIG = {
    'default': f"{settings.RATE_LIMIT_PER_MINUTE}/minute",
    'model_update': "1/hour",  # Only 1 model update per hour
    'dashboard': "120/minute"
}


if __name__ == "__main__":
    # Print configuration (for debugging)
    print(f"App Name: {settings.APP_NAME}")
    print(f"Environment: {settings.ENVIRONMENT}")
    print(f"Redis URL: {settings.REDIS_URL}")
    print(f"Data Dir: {settings.DATA_DIR}")
    print(f"Models Dir: {settings.MODELS_DIR}")
    print(f"API Key Set: {'Yes' if settings.ANTHROPIC_API_KEY else 'No'}")