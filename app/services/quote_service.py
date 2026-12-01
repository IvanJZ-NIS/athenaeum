from datetime import datetime

from app.services.planner_time import DEFAULT_ZONE, zone_for


THEMES = {"wisdom": 0, "knowledge": 1, "intention": 2}


class QuoteService:
    @staticmethod
    def select_daily_quote(quotes, timezone_name=DEFAULT_ZONE, *, today=None, theme=None):
        active = sorted((item for item in quotes if item.is_active), key=lambda item: item.quote_id)
        if not active:
            return None
        today = today or datetime.now(zone_for(timezone_name)).date()
        day = today.toordinal()
        if theme is None:
            return active[day % len(active)]

        themed = [item for item in active if item.theme == theme]
        by_philosopher = {}
        for item in themed or active:
            by_philosopher.setdefault(item.philosopher_name, []).append(item)
        authors = sorted(by_philosopher)

        # Stagger the authors across workspaces and rotate each author's passages on their turns.
        turn, author_index = divmod(day + THEMES.get(theme, 0), len(authors))
        passages = by_philosopher[authors[author_index]]
        return passages[turn % len(passages)]
