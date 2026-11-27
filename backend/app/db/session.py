from collections.abc import Iterator
from functools import lru_cache
import logging

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import database_url
from app.core.errors import ApiError

logger = logging.getLogger(__name__)


@lru_cache
def session_factory():
    engine = create_engine(database_url(), poolclass=NullPool,
                           connect_args={"connect_timeout": 10, "prepare_threshold": None})
    return sessionmaker(bind=engine)


def get_session() -> Iterator[Session]:
    try:
        factory = session_factory()
    except ValueError:
        raise ApiError(503, "DATABASE_UNAVAILABLE", "GreenTrack's database is not configured.") from None
    try:
        with factory() as session:
            yield session
    except SQLAlchemyError as error:
        logger.error("Database request failed (%s)", type(error).__name__)
        raise ApiError(503, "DATABASE_UNAVAILABLE", "The database is temporarily unavailable. Try again.") from None
