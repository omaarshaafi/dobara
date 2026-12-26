from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
# Also puts ANTHROPIC_API_KEY where the SDK looks. Real environment variables win.
load_dotenv(BACKEND_DIR.parent / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DOBARA_", extra="ignore"
    )

    db_path: Path = BACKEND_DIR / "dobara.db"
    case_ttl_hours: int = 24
    max_upload_mb: int = 10
    max_pages: int = 150
    rate_limit_per_minute: int = 20
    model_dir: Path = BACKEND_DIR / "models"
    static_dir: Path = BACKEND_DIR.parent / "frontend" / "dist"
    llm_model: str = "claude-opus-5-6"
    llm_timeout_seconds: float = 90.0


settings = Settings()
