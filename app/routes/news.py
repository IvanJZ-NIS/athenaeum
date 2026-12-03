from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.repositories.news_repository import NewsRepository
from app.repositories.study_repository import has_column
from app.services.dashboard_service import DashboardService
from app.services.feed_fetch_service import APPROVED_FEEDS, FeedError
from app.services.news_service import NewsService
from app.utils.decorators import learner_required


news_bp = Blueprint("news", __name__, url_prefix="/agora")


@news_bp.get("/")
@learner_required
def sources():
    query = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    if len(query) > 120 or len(category) > 48:
        abort(400)
    ready = NewsRepository.ready()
    user_id = g.user.user_id
    available = NewsRepository.sources(user_id) if ready else []
    found = [row for row in available if query.casefold() in row["name"].casefold()
             and (not category or row["category"] == category)]
    reading_category = request.args.get("reading_category", "")
    categories = sorted({row["category"] for row in available if row["category"]})
    bookmarks = NewsRepository.bookmarks(user_id) if ready else []
    reading_categories = sorted(set(categories) | {item["category"] for item in bookmarks if item["category"]})
    if reading_category not in ("", "_unclassified", *reading_categories):
        abort(400)
    if reading_category:
        bookmarks = [item for item in bookmarks if (item["category"] or "_unclassified") == reading_category]
    return render_template("news/source.html", sources=found, query=query, ready=ready, category=category,
                           categories=categories, bookmarks=bookmarks, reading_category=reading_category,
                           reading_categories=reading_categories,
                           category_ready=ready and has_column("news_bookmarks", "category"),
                           approved=APPROVED_FEEDS), {"Cache-Control": "private, no-store"}


@news_bp.post("/source/<int:source_id>")
@learner_required
def subscribe(source_id):
    if not NewsRepository.ready():
        abort(503)
    source = next((row for row in NewsRepository.sources(g.user.user_id) if row["source_id"] == source_id), None)
    if not source or APPROVED_FEEDS.get(source["source_key"]) != source["feed_url"]:
        abort(404)
    if request.form.get("enabled") not in ("yes", "no"):
        abort(400)
    if not NewsRepository.subscribe(g.user.user_id, source_id, request.form["enabled"] == "yes"):
        abort(404)
    if request.form["enabled"] == "yes":
        if not source["last_successful_fetch_at"]:
            try:
                updated = NewsService.refresh_source(source)
                flash("Following now. Headlines are available in The Agora." if updated else
                      "Following now. The first refresh was requested recently. Try Refresh sources shortly.",
                      "success")
            except FeedError:
                flash("Following now. The publisher is unavailable. Try Refresh sources shortly.", "error")
        else:
            flash("Following now. Cached headlines are available in The Agora.", "success")
    return redirect(url_for("news.sources", q=request.args.get("q"), category=request.args.get("category")))


@news_bp.post("/refresh")
@learner_required
def refresh():
    if not NewsRepository.ready():
        abort(503)
    try:
        filters = DashboardService.filters(request.form)
    except ValueError as error:
        abort(400, description=str(error))
    try:
        updated, unavailable = NewsService.refresh(g.user.user_id)
        if unavailable:
            flash(f"{unavailable} source(s) could not be refreshed. Cached headlines are still available.", "error")
        if updated:
            flash(f"Checked {updated} source(s) for updates.", "success")
        if not updated and not unavailable:
            flash("The shared cache was checked recently. Try again in a few minutes.")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("main.dashboard", **filters) + "#agora")


@news_bp.post("/bookmark")
@learner_required
def bookmark():
    if not NewsRepository.ready():
        abort(503)
    try:
        NewsService.save_bookmark(g.user.user_id, request.form.get("title", ""), request.form.get("url", ""))
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("news.sources") + "#bookmarks")


@news_bp.post("/bookmark/<int:bookmark_id>/delete")
@learner_required
def remove_bookmark(bookmark_id):
    if not NewsRepository.ready():
        abort(503)
    if not 0 < bookmark_id < 2**64 or not NewsRepository.delete_bookmark(g.user.user_id, bookmark_id):
        abort(404)
    return redirect(url_for("news.sources") + "#bookmarks")


@news_bp.post("/bookmark/<int:bookmark_id>/category")
@learner_required
def categorize(bookmark_id):
    if not NewsRepository.ready() or not has_column("news_bookmarks", "category"):
        abort(503)
    category = request.form.get("category", "")
    user_id = g.user.user_id
    categories = {item["category"] for item in NewsRepository.sources(user_id)}
    categories.update(item["category"] for item in NewsRepository.bookmarks(user_id))
    if category and category not in categories:
        abort(400)
    if not 0 < bookmark_id < 2**64 or not NewsRepository.categorize(user_id, bookmark_id, category or None):
        abort(404)
    flash("Reading-list category updated.", "success")
    return redirect(url_for("news.sources", _anchor="bookmarks"))


@news_bp.post("/articles/<int:item_id>/save")
@learner_required
def save_article(item_id):
    if not NewsRepository.ready():
        abort(503)
    if not 0 < item_id < 2**64:
        abort(404)
    item = NewsRepository.followed_item(g.user.user_id, item_id)
    if not item or APPROVED_FEEDS.get(item["source_key"]) != item["feed_url"]:
        abort(404)
    try:
        filters = DashboardService.filters(request.form)
    except ValueError as error:
        abort(400, description=str(error))
    try:
        title = item["title"]
        if len(title) > 150:
            title = title[:149].rstrip() + "…"
        NewsService.save_bookmark(g.user.user_id, title, item["url"], item["category"])
        flash("Article saved to your reading list.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("main.dashboard", _anchor="agora", featured=item_id, **filters))
