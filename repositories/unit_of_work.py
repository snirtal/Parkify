"""SQLAlchemy transaction adapter for the business unit-of-work contract."""

from __future__ import annotations

import logging
from types import TracebackType

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from repositories.domain_mapping import build_domain_repositories
from services.exceptions import ConstraintConflict

logger = logging.getLogger("parkify.service.transaction")


class SqlAlchemyUnitOfWork:
    """Keep domain entities and their relational rows in one atomic session."""

    def __init__(
        self,
        session: Session,
        *,
        close_session: bool = False,
        lock_timeout_ms: int | None = 3000,
    ) -> None:
        if lock_timeout_ms is not None and not 1 <= int(lock_timeout_ms) <= 60_000:
            raise ValueError("lock_timeout_ms must be between 1 and 60000")
        self.session = session
        facade = build_domain_repositories(session)
        self._mapper = facade.mapper
        self.repositories = facade.repositories
        self._close_session = close_session
        self._lock_timeout_ms = None if lock_timeout_ms is None else int(lock_timeout_ms)
        self._timeout_applied = False

    def __enter__(self) -> SqlAlchemyUnitOfWork:
        self._apply_lock_timeout()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        try:
            if exc_type is not None:
                self.rollback()
        finally:
            if self._close_session:
                self.session.close()

    def flush(self) -> None:
        try:
            self._mapper.sync()
            self.session.flush()
            self._mapper.accept_flush()
        except IntegrityError as exc:
            self._reject(exc, "The operation conflicts with existing data.")
        except OperationalError as exc:
            self._reject(
                exc,
                "The operation could not be completed because of a concurrent update.",
            )

    def commit(self) -> None:
        try:
            self.flush()
            self.session.commit()
        except IntegrityError as exc:
            self._reject(exc, "The operation conflicts with existing data.")
        except OperationalError as exc:
            self._reject(
                exc,
                "The operation could not be completed because of a concurrent update.",
            )

    def rollback(self) -> None:
        if self.session.in_transaction():
            self.session.rollback()
        self._mapper.reset()

    def _apply_lock_timeout(self) -> None:
        if self._lock_timeout_ms is None or self._timeout_applied:
            return
        self.session.execute(text(f"SET LOCAL lock_timeout = '{self._lock_timeout_ms}ms'"))
        self._timeout_applied = True

    def _reject(self, exc: Exception, message: str) -> None:
        logger.error("transaction rejected (%s)", type(exc).__name__)
        self.rollback()
        raise ConstraintConflict(message) from exc


def unit_of_work_factory(session_factory, *, lock_timeout_ms: int | None = 3000):
    """Open one persistence session for each business operation."""

    def factory() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(
            session_factory(),
            close_session=True,
            lock_timeout_ms=lock_timeout_ms,
        )

    return factory
