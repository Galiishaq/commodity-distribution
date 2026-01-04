import os


def get_postgres_uri() -> str:
    host = os.environ.get("DB_HOST", "localhost")
    port = os.environ.get("DB_PORT", "5432")
    user = os.environ.get("DB_USER", "distribution")
    password = os.environ.get("DB_PASS", "distribution")
    db = os.environ.get("DB_NAME", "distribution")
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{db}"


def get_jwt_secret() -> str:
    return os.environ.get("JWT_SECRET", "change-me-in-production")


def get_jwt_algorithm() -> str:
    return os.environ.get("JWT_ALGORITHM", "HS256")


def get_jwt_expiry_minutes() -> int:
    return int(os.environ.get("JWT_EXPIRY_MINUTES", "60"))
