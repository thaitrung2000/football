import os
from pathlib import Path

from dotenv import load_dotenv

# Thư mục gốc của project
BASE_DIR = Path(__file__).resolve().parent.parent

# Đọc file .env ở thư mục gốc
load_dotenv(BASE_DIR / ".env")

# API-Football
API_KEY = os.getenv("API_FOOTBALL_KEY", "")
API_HOST = os.getenv(
    "API_FOOTBALL_HOST",
    "v3.football.api-sports.io",
)

# URL API
API_BASE_URL = f"https://{API_HOST}"

# Database
DATABASE_PATH = BASE_DIR / "data" / "football.db"

# Thư mục lưu model
MODELS_DIR = BASE_DIR / "models"

# Thư mục log
LOGS_DIR = BASE_DIR / "logs"