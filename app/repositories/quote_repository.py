import json
from functools import lru_cache
from pathlib import Path

from app.models.philosophical_quote import PhilosophicalQuote


@lru_cache(maxsize=1)
def curated_quotes():
    path = Path(__file__).resolve().parents[1] / "data" / "daily_quotes.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        attribution = data["attribution"]
        return tuple(PhilosophicalQuote(**attribution, **entry) for entry in data["quotes"])
    except (OSError, ValueError, TypeError, KeyError):
        return ()


def panel_quote(theme):
    target = {"archive": "04-40", "study": "04-02"}.get(theme)
    return next((item for item in curated_quotes() if item.quote_id == target and item.is_active), None)
