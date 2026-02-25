from typing import List
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "FastAPI Project"
    VERSION: str = "1.0.0"
    DESCRIPTION: str = "A FastAPI project with Supabase integration"
    
    # SECRET_KEY: str  # Commented out - not using authentication
    # ALGORITHM: str = "HS256"
    # ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    SUPABASE_URL: str
    SUPABASE_KEY: str
    PERPLEXITY_API_KEY: str
    
    ALLOWED_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:8000"]
    
    class Config:
        env_file = ".env"
        extra = "allow"

settings = Settings()