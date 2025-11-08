from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
from dotenv import load_dotenv

# Load once at module import
load_dotenv()

class Settings(BaseSettings):
    """Application settings with validation"""
    
    # Telegram Bot
    TG_BOT_TOKEN: str = Field(..., description="Telegram bot token")
    
    # Webhook
    WEB_SERVER_HOST: str
    WEB_SERVER_PORT: int
    WEBHOOK_PATH: str
    WEBHOOK_SECRET: str
    BASE_WEBHOOK_URL: str = Field(..., description="Base webhook URL that telegrams sends updates to")
    
    # Database
    DB_USER: str = Field(..., description="Database user")
    DB_PASSWORD: str = Field(..., description="Database password")
    DB_HOST: str
    DB_PORT: int
    DB_NAME: str = Field(..., description="Database name")
    
    # LLM
    MODEL_NAME: str
    MODEL_BASE_URL: str
    
    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()