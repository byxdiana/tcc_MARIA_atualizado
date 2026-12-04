import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BASE_DIR / "instance"


def normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+psycopg" not in url.split("://", 1)[0]:
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _sqlite_default() -> str:
    return f"sqlite:///{INSTANCE_DIR / 'iris.db'}"


class BaseConfig:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")
    SQLALCHEMY_DATABASE_URI = normalize_database_url(
        os.environ.get("DATABASE_URL", _sqlite_default())
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024
    RATELIMIT_ENABLED = True
    RATELIMIT_HEADERS_ENABLED = False
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    TRUSTED_PROXIES = [
        item.strip()
        for item in os.environ.get("TRUSTED_PROXIES", "127.0.0.1,::1").split(",")
        if item.strip()
    ]
    SESSION_REFRESH_EACH_REQUEST = False
    JSON_AS_ASCII = False
    # Acesso HTTP do gunicorn não registra caminho: rotas de apoio não vão para log.
    LOG_SENSITIVE_PATHS = True
    SHOW_RESET_LINK = False


class DevelopmentConfig(BaseConfig):
    DEBUG = False
    SHOW_RESET_LINK = True


class TestingConfig(BaseConfig):
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {
        "connect_args": {"check_same_thread": False},
        "poolclass": __import__("sqlalchemy.pool", fromlist=["StaticPool"]).StaticPool,
    }
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    SESSION_COOKIE_SECURE = False
    SHOW_RESET_LINK = True


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "1") == "1"

    def __init__(self):
        key = os.environ.get("SECRET_KEY", "")
        if len(key) < 24:
            raise RuntimeError("Defina SECRET_KEY com pelo menos 24 caracteres.")
        self.SECRET_KEY = key


def config_by_name(name: str | None):
    env = name or os.environ.get("FLASK_ENV", "development")
    if env in ("test", "testing"):
        return TestingConfig
    if env == "production":
        return ProductionConfig()
    return DevelopmentConfig
