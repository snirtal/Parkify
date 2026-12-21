"""Persistence-independent transaction contract for business operations."""

from __future__ import annotations

from collections.abc import Callable
from types import TracebackType
from typing import Protocol, Self

from repositories.contracts import Repositories


class UnitOfWork(Protocol):
    """Repositories share one atomic transaction; implementations own storage."""

    repositories: Repositories

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...

    def flush(self) -> None: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


UnitOfWorkFactory = Callable[[], UnitOfWork]


def repositories_of(uow: UnitOfWork) -> Repositories:
    return uow.repositories
