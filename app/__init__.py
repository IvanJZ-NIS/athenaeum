from flask import Flask
from flask_wtf.csrf import CSRFProtect

from config import Config

csrf = CSRFProtect()


def create_app():

    app = Flask(__name__)
    app.config.from_object(Config)

    csrf.init_app(app)

    # Database connection lifecycle
    from app.database import close_db

    app.teardown_appcontext(close_db)

    # Authentication lifecycle
    from app.utils.decorators import load_logged_in_user

    app.before_request(load_logged_in_user)

    # Import blueprints
    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.admin import admin_bp
    from app.routes.support import support_bp

    # Register blueprints
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(support_bp)

    return app