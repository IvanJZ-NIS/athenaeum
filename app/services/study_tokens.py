from flask import current_app
from itsdangerous import BadData, URLSafeTimedSerializer


def issue(purpose, data):
    return URLSafeTimedSerializer(current_app.secret_key, salt=purpose).dumps(data)


def read(purpose, token, user_id, max_age=3600):
    try:
        data = URLSafeTimedSerializer(current_app.secret_key, salt=purpose).loads(token, max_age=max_age)
    except BadData:
        raise ValueError("This form has expired or is invalid. Open a fresh form.") from None
    if data["user_id"] != user_id:
        raise ValueError("This form belongs to a different learner.")
    return data
