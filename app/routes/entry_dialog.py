from flask import request, url_for


def fragment_requested():
    return request.headers.get("X-Athenaeum-Dialog") == "1"


def form_saved(*, location=None):
    headers = {"Cache-Control": "private, no-store"}
    if location:
        headers["X-Athenaeum-Location"] = url_for(location)
    return "", 204, headers
