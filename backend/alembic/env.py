from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app import models  # Register all mapped classes before autogeneration.
from app.core.config import settings
from app.database.base import Base

if context.config.config_file_name:
    fileConfig(context.config.config_file_name)

options = dict(target_metadata=Base.metadata, compare_type=True)
if context.is_offline_mode():
    context.configure(url=settings.sync_database_url, literal_binds=True, **options)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(settings.sync_database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, **options)
        with context.begin_transaction():
            context.run_migrations()
