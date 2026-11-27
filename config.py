import os
from dotenv import load_dotenv
from datetime import timedelta

load_dotenv()

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

SESSION_COOKIE_SECURE = (
    os.getenv("COOKIE_SECURE", "false").lower() == "true"
)

PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

class Config:

    SECRET_KEY = os.environ["SECRET_KEY"]

    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_USER = os.environ["DB_USER"]
    DB_PASSWORD = os.environ["DB_PASSWORD"]
    DB_NAME = os.getenv("DB_NAME", "athenaeum")