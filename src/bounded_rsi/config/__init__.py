import os
from dataclasses import dataclass

@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv('DATABASE_URL', 'sqlite:///rsi.db')
    llm_base_url: str = os.getenv('LLM_BASE_URL', 'https://api.openai.com/v1')
    llm_api_key: str = os.getenv('LLM_API_KEY', '')
    llm_model: str = os.getenv('LLM_MODEL', 'mock')
    sandbox_backend: str = os.getenv('SANDBOX_BACKEND', 'simulator')
