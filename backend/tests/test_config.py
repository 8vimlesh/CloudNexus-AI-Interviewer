from pydantic import SecretStr

from app.core.config import Settings


def test_render_database_url_and_vercel_origin():
    config = Settings(
        _env_file=None,
        database_url="postgres://user:password@db.example/db",
        redis_url="redis://redis.example:6379/0",
        jwt_secret_key=SecretStr("x" * 32),
        frontend_base_url="https://cloudnexus.vercel.app/",
        cors_origins="https://preview.vercel.app, https://cloudnexus.vercel.app",
    )
    assert config.database_url == "postgresql+asyncpg://user:password@db.example/db"
    assert config.sync_database_url == "postgresql+psycopg2://user:password@db.example/db"
    assert config.cors_origins == ["https://preview.vercel.app", "https://cloudnexus.vercel.app"]


def test_explicit_sync_database_url_is_normalized():
    config = Settings(
        _env_file=None,
        database_url="postgresql://user:password@db.example/db",
        sync_database_url="postgresql+asyncpg://user:password@db.example/db",
        redis_url="redis://redis.example:6379/0",
        jwt_secret_key=SecretStr("x" * 32),
    )
    assert config.database_url.startswith("postgresql+asyncpg://")
    assert config.sync_database_url.startswith("postgresql+psycopg2://")
