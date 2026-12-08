import json

from app.api import app as fastapi_app
from app.languages import OUTPUT_LANGUAGES
from app.wav_api import wav_duration_endpoint


GET_RESPONSES = {
    "/health": {"status": "ok"},
    "/languages": {"languages": OUTPUT_LANGUAGES},
}


def app(environ, start_response):
    """Legacy WSGI entry point preserved for existing WSGI tests."""
    path = environ["PATH_INFO"]
    if path == "/audio/duration":
        return wav_duration_endpoint(environ, start_response)
    headers = [("Content-Type", "application/json")]

    if path not in GET_RESPONSES:
        status = "404 Not Found"
        result = {"error": "Unknown endpoint"}
    elif environ["REQUEST_METHOD"] != "GET":
        status = "405 Method Not Allowed"
        headers.append(("Allow", "GET"))
        result = {"error": "Use GET"}
    else:
        status = "200 OK"
        result = GET_RESPONSES[path]

    start_response(status, headers)
    return [json.dumps(result).encode("utf-8")]