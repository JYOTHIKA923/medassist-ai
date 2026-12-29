"""Starts the Flask app inside the browser. worker.mjs calls handle() for every /api/ request of the page."""
import sys

sys.path[:0] = ["/medassist/light", "/medassist/libs", "/medassist"]

import app.routes as routes
from app import create_app
from app.services.chat_pdf import CSS, chat_html
from app.services.emergency import MapServiceError


def no_server_map(*_):          # the page asks OpenStreetMap itself, see emergency.js
    raise MapServiceError("no server")


def chat_page(title, rows, font_dir):       # the browser prints this page to a PDF and joins Kannada and Hindi letters itself
    css = CSS.replace("url(", "url(static/fonts/")
    css += "@page{margin:16mm}body{font-family:latin,sans-serif}.kn{font-family:kannada,sans-serif}.hi{font-family:hindi,sans-serif}"
    return f'<meta charset="utf-8"><title>MedAssist_Chat_Summary</title><style>{css}</style>{chat_html(title, rows)}'.encode()


routes.find_hospitals, routes.build_chat_pdf = no_server_map, chat_page
flask_app = create_app()
assert flask_app.instance_path == "/var/app-instance", flask_app.instance_path     # saved by worker.mjs
web = flask_app.test_client()
web.set_cookie("medassist_user", "0" * 32)      # the history stays in this browser, so there is one user


def handle(method, url, headers, body):
    r = web.open(url, method=method, headers=[(k, v) for k, v in headers if k.lower() != "content-length"], data=body)
    return r.status_code, r.headers.get("Content-Type", ""), r.data
