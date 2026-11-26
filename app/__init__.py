from flask import Flask
from flask_wtf.csrf import CSRFProtect
from config import Config

csrf = CSRFProtect()


def create_app():

    app = Flask(__name__)

    app.config.from_object(Config)

    csrf.init_app(app)

    # Register database cleanup
    from app.database import close_db

    app.teardown_appcontext(close_db)

    # Register routes
    from app.routes.main import main_bp

    app.register_blueprint(main_bp)

    return app