"""Vehicle repository."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.orm import Vehicle
from repositories.base import SqlAlchemyCrudRepository, _guarded
from repositories.contracts import VehicleRepository


class SqlAlchemyVehicleRepository(SqlAlchemyCrudRepository[Vehicle]):
    def __init__(self, session: Session) -> None:
        super().__init__(session, Vehicle)

    @_guarded("get_by_plate")
    def get_by_plate(self, plate_number: str) -> Vehicle | None:
        self.logger.debug("get_by_plate")
        statement = select(Vehicle).where(Vehicle.plate_number == plate_number)
        return self.session.scalar(statement)
