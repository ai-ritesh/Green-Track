from alembic import context
from sqlalchemy import create_engine, pool, text

from app.core.config import database_url
from app.db.base import Base

url = database_url(direct=True)
if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.begin() as connection:
        # Serialize migrations when two deployments build at the same time.
        connection.execute(text("SELECT pg_advisory_xact_lock(714522604128)"))
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
