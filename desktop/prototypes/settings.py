"""Prototype-only settings overrides; never used by hosted deployments."""
import os
from pathlib import Path
import secrets

_DATA_ROOT = Path(
    os.environ.get(
        "PLOTTWIST_PROTOTYPE_DATA_DIR",
        Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        / "Plottwist" / "ShellPrototype",
    )
).expanduser().resolve()
_DATA_ROOT.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("DJANGO_SECRET_KEY", secrets.token_urlsafe(48))
os.environ.setdefault("DJANGO_DEBUG", "True")
os.environ.setdefault("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")
os.environ.setdefault("DB_ENGINE", "sqlite")
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ["GROQ_API_KEY"] = ""
os.environ["GOOGLE_OAUTH_CLIENT_ID"] = ""
os.environ["GOOGLE_OAUTH_CLIENT_SECRET"] = ""

from config.settings import *  # noqa: E402,F403

DEBUG = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": _DATA_ROOT / "prototype.sqlite3",
    }
}
EXECUTION_ARTIFACT_ROOT = _DATA_ROOT / "executions"
MEDIA_ROOT = _DATA_ROOT / "media"
STATIC_ROOT = _DATA_ROOT / "staticfiles"
