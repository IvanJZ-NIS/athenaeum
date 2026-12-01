from flask import Flask, g
from flask_wtf.csrf import CSRFProtect
from config import Config

csrf = CSRFProtect()


def create_app(config_overrides=None):

    app = Flask(__name__)
    app.config.from_object(Config())
    if config_overrides:
        app.config.update(config_overrides)

    required = ("SECRET_KEY", "DB_USER", "DB_PASSWORD")
    missing = [name for name in required if not app.config.get(name)]
    if missing:
        raise RuntimeError(f"Set these values in .env: {', '.join(missing)}")

    csrf.init_app(app)

    # Database connection lifecycle
    from app.database import close_db

    app.teardown_appcontext(close_db)

    # Authentication lifecycle
    from app.utils.decorators import load_logged_in_user

    app.before_request(load_logged_in_user)

    from app.services.remember_service import RememberService

    @app.after_request
    def clear_invalid_remember_cookie(response):
        return RememberService.cookie(response) if g.get("clear_remember") else response

    # Import blueprints
    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.admin import admin_bp
    from app.routes.support import support_bp
    from app.routes.subjects import subjects_bp
    from app.routes.tasks import tasks_bp
    from app.routes.archives import archives_bp
    from app.routes.notes import notes_bp
    from app.routes.materials import materials_bp
    from app.routes.flashcards import flashcards_bp
    from app.routes.quizzes import quizzes_bp
    from app.routes.dialectics import dialectics_bp
    from app.routes.study_generation import study_generation_bp
    from app.routes.study import study_bp
    from app.routes.calendar import calendar_bp
    from app.routes.news import news_bp
    from app.services.planner_time import duration_label, local_time
    from app.services.heatmap_service import intensity
    from app.repositories.quote_repository import panel_quote

    # Register blueprints
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(support_bp)
    app.register_blueprint(subjects_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(archives_bp)
    app.register_blueprint(notes_bp)
    app.register_blueprint(materials_bp)
    app.register_blueprint(flashcards_bp)
    app.register_blueprint(quizzes_bp)
    app.register_blueprint(dialectics_bp)
    app.register_blueprint(study_generation_bp)
    app.register_blueprint(study_bp)
    app.register_blueprint(calendar_bp)
    app.register_blueprint(news_bp)
    from app.routes.calendar import index as planner_index
    app.add_url_rule("/planner/", "planner", planner_index)
    app.add_template_filter(local_time)
    app.add_template_filter(duration_label)
    app.add_template_filter(intensity, "heat_intensity")
    app.add_template_global(panel_quote)

    return app
