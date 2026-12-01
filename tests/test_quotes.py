from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

from app.repositories.quote_repository import curated_quotes
from app.services.quote_service import QuoteService


def test_local_catalog_rotates_and_includes_source_and_portrait():
    entries = curated_quotes()
    assert len(entries) == len({entry.quote_id for entry in entries}) == 30
    today = date(2026, 12, 1)
    chosen = QuoteService.select_daily_quote(entries, today=today)
    assert chosen == QuoteService.select_daily_quote(reversed(entries), today=today)
    assert chosen != QuoteService.select_daily_quote(entries, today=today + timedelta(days=1))
    assert chosen.translator == "George Long" and "#book-" in chosen.source_url
    assert chosen.image_license == "CC0 1.0"
    root = Path(__file__).resolve().parents[1]
    assert (root / "app/static" / chosen.portrait_path).is_file()
    assert QuoteService.select_daily_quote([replace(chosen, is_active=False)], today=today) is None
    assert QuoteService.select_daily_quote([], today=today) is None
