from app import create_app
from app.database import get_db

app = create_app()


with app.app_context():

    db = get_db()

    cursor = db.cursor()

    try:

        cursor.execute("SELECT DATABASE(), VERSION()")

        result = cursor.fetchone()

        print("Database connection successful!")
        print("Connected database:", result[0])
        print("MySQL version:", result[1])

    finally:

        cursor.close()