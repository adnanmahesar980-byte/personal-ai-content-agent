import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]

APP_NAME = os.getenv("APP_NAME", "Personal AI LinkedIn Content Agent")
APP_ENV = os.getenv("APP_ENV", "development")
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))
AI_PROVIDER = os.getenv("AI_PROVIDER", "openai-compatible")
AI_API_BASE_URL = os.getenv("AI_API_BASE_URL", "").rstrip("/")
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_MODEL = os.getenv("AI_MODEL", "")
DATABASE_PATH = Path(
    os.getenv("DATABASE_PATH", str(PROJECT_ROOT / "data" / "app.sqlite3"))
)
if not DATABASE_PATH.is_absolute():
    DATABASE_PATH = PROJECT_ROOT / DATABASE_PATH
LINKEDIN_POSTS_DIR = Path(
    os.getenv("LINKEDIN_POSTS_DIR", str(PROJECT_ROOT / "data" / "linkedin_posts"))
)
if not LINKEDIN_POSTS_DIR.is_absolute():
    LINKEDIN_POSTS_DIR = PROJECT_ROOT / LINKEDIN_POSTS_DIR
PROJECT_REPORT_PATH = PROJECT_ROOT / "data" / "project_report.md"
