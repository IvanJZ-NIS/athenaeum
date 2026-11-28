import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv


class Config:

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    def __init__(self):
        load_dotenv(Path(__file__).with_name(".env"))
        self.SECRET_KEY = os.getenv("SECRET_KEY")
        self.DB_HOST = os.getenv("DB_HOST", "localhost")
        self.DB_PORT = int(os.getenv("DB_PORT", "3306"))
        self.DB_USER = os.getenv("DB_USER")
        self.DB_PASSWORD = os.getenv("DB_PASSWORD")
        self.DB_NAME = os.getenv("DB_NAME", "athenaeum")
        self.SESSION_COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
