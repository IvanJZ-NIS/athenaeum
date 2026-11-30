import mysql.connector
from flask import current_app, g


def get_db():
    """Share one MySQL connection within a Flask application context."""

    if "db" not in g:

        g.db = mysql.connector.connect(
            host=current_app.config["DB_HOST"],
            port=current_app.config["DB_PORT"],
            user=current_app.config["DB_USER"],
            password=current_app.config["DB_PASSWORD"],
            database=current_app.config["DB_NAME"],
            time_zone="+00:00",
            connection_timeout=5
        )

    return g.db


def close_db(error=None):

    db = g.pop("db", None)

    if db is not None:
        db.close()
