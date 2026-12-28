"""Used by the online server (gunicorn wsgi:app). On a computer use run.py."""
from werkzeug.middleware.proxy_fix import ProxyFix

from app import create_app

app = create_app()
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)      # tells Flask that the visitor came over https
