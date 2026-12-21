"""Operator account repository."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.orm import User
from repositories.base import SqlAlchemyCrudRepository, _guarded
from repositories.contracts import UserRepository


class SqlAlchemyUserRepository(SqlAlchemyCrudRepository[User]):
    def __init__(self, session: Session) -> None:
        super().__init__(session, User)

    @_guarded("get_by_email")
    def get_by_email(self, email: str) -> User | None:
        self.logger.debug("get_by_email")
        statement = select(User).where(User.email == email)
        return self.session.scalar(statement)
