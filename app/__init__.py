from pathlib import Path
from flask import Flask
from .services.engine import MedAssistEngine

VERSION = "8.2"      # shown at the top right of the page, so you can see which copy is running


def create_app():
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

    app.jinja_env.globals["version"] = VERSION

    base_dir = Path(__file__).resolve().parent.parent
    engine = MedAssistEngine(base_dir / "data", base_dir / "models")

    from .routes import register_routes
    register_routes(app, engine)
    return app
