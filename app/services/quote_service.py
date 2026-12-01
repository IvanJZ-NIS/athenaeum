from datetime import datetime
from zoneinfo import ZoneInfo


class QuoteService:
    @staticmethod
    def select_daily_quote(quotes, timezone_name="Asia/Manila", *, today=None):
        active = sorted((item for item in quotes if item.is_active), key=lambda item: item.quote_id)
        if not active:
            return None
        today = today or datetime.now(ZoneInfo(timezone_name)).date()
        return active[today.toordinal() % len(active)]
