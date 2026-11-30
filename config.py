import os
from datetime import timedelta
from pathlib import Path


from dotenv import load_dotenv
from app.services.scheduling.interval_scheduler import IntervalScheduler

BASE_DIR = Path(__file__).resolve().parent

class Config:

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    UPLOAD_FOLDER = BASE_DIR / "instance" / "uploads"
    MAX_FILE_SIZE = 10 * 1024 * 1024
    MAX_CONTENT_LENGTH = 12 * 1024 * 1024
    EXTERNAL_GENERATION_ENABLED = False

    def __init__(self):
        load_dotenv(Path(__file__).with_name(".env"))
        self.SECRET_KEY = os.getenv("SECRET_KEY")
        self.DB_HOST = os.getenv("DB_HOST", "localhost")
        self.DB_PORT = int(os.getenv("DB_PORT", "3306"))
        self.DB_USER = os.getenv("DB_USER")
        self.DB_PASSWORD = os.getenv("DB_PASSWORD")
        self.DB_NAME = os.getenv("DB_NAME", "athenaeum")
        self.SESSION_COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
        self.REMEMBER_ME_DAYS = int(os.getenv("REMEMBER_ME_DAYS", "30"))
        if not 1 <= self.REMEMBER_ME_DAYS <= 90:
            raise ValueError("REMEMBER_ME_DAYS must be between 1 and 90.")
        self.LOCAL_SUMMARIES_ENABLED = os.getenv("LOCAL_SUMMARIES_ENABLED", "true").lower() == "true"
        self.LOCAL_STUDY_GENERATION_ENABLED = os.getenv("LOCAL_STUDY_GENERATION_ENABLED", "true").lower() == "true"
        self.STUDY_NEW_CARD_LIMIT = int(os.getenv("STUDY_NEW_CARD_LIMIT", "10"))
        if not 0 <= self.STUDY_NEW_CARD_LIMIT <= 100:
            raise ValueError("STUDY_NEW_CARD_LIMIT must be between 0 and 100.")
        self.STUDY_SCHEDULER = IntervalScheduler(
            again_minutes=int(os.getenv("STUDY_AGAIN_MINUTES", "10")),
            good_days=int(os.getenv("STUDY_GOOD_DAYS", "3")),
            easy_days=int(os.getenv("STUDY_EASY_DAYS", "7")),
            max_interval=int(os.getenv("STUDY_MAX_INTERVAL_DAYS", "365")),
        )
