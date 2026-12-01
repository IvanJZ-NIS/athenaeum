from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.repositories.quote_repository import curated_quotes
from app.services import quote_service
from app.services.quote_service import THEMES, QuoteService


def test_local_catalog_rotates_and_includes_source_and_portrait():
    entries = curated_quotes()
    assert len(entries) == len({entry.quote_id for entry in entries}) == 33
    marcus = [entry for entry in entries if entry.philosopher_name == "Marcus Aurelius"]
    today = date(2026, 12, 1)
    chosen = QuoteService.select_daily_quote(marcus, today=today)
    assert chosen == QuoteService.select_daily_quote(reversed(marcus), today=today)
    assert chosen != QuoteService.select_daily_quote(marcus, today=today + timedelta(days=1))
    assert chosen.translator == "George Long" and "#book-" in chosen.source_url
    assert chosen.image_license == "CC0 1.0"
    root = Path(__file__).resolve().parents[1]
    assert (root / "app/static" / chosen.portrait_path).is_file()
    assert QuoteService.select_daily_quote([replace(chosen, is_active=False)], today=today) is None
    assert QuoteService.select_daily_quote([], today=today) is None


def test_workspace_rotation_keeps_attribution_and_changes_philosopher():
    entries = curated_quotes()
    static_root = Path(__file__).resolve().parents[1] / "app/static"
    for delta in range(28):
        today = date(2026, 12, 1) + timedelta(days=delta)
        selected = {theme: QuoteService.select_daily_quote(entries, today=today, theme=theme) for theme in THEMES}
        assert len({quote.quote_id for quote in selected.values()}) == 3
        assert len({quote.philosopher_name for quote in selected.values()}) == 2
        for theme, quote in selected.items():
            assert quote.theme == theme
            assert quote == QuoteService.select_daily_quote(reversed(entries), today=today, theme=theme)
            tomorrow = QuoteService.select_daily_quote(entries, today=today + timedelta(days=1), theme=theme)
            assert quote.philosopher_name != tomorrow.philosopher_name
            assert quote.portrait_path != tomorrow.portrait_path
            assert (static_root / quote.portrait_path).is_file()
            assert all((quote.source_url, quote.translator, quote.image_license, quote.image_attribution))


def test_daily_rotation_uses_local_midnight_and_handles_small_collections(monkeypatch):
    class FixedClock:
        @staticmethod
        def now(zone):
            return datetime(2026, 12, 1, 16, tzinfo=timezone.utc).astimezone(zone)

    monkeypatch.setattr(quote_service, "datetime", FixedClock)
    entries = curated_quotes()
    manila = QuoteService.select_daily_quote(entries, theme="knowledge")
    new_york = QuoteService.select_daily_quote(entries, "America/New_York", theme="knowledge")
    assert manila == QuoteService.select_daily_quote(entries, today=date(2026, 12, 2), theme="knowledge")
    assert new_york == QuoteService.select_daily_quote(entries, today=date(2026, 12, 1), theme="knowledge")
    assert manila != new_york
    assert QuoteService.select_daily_quote([manila], theme="intention") == manila
    assert QuoteService.select_daily_quote([replace(manila, is_active=False)], theme="knowledge") is None
