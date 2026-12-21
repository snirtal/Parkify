"""Parking-spot repository.

Spot occupancy is not stored. Sessions, reservations, and maintenance_reason
remain the records that describe how a spot is being used.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from models.orm import Floor, ParkingSpot
from repositories.base import SqlAlchemyCrudRepository, _guarded
from repositories.contracts import ParkingSpotRepository


class SqlAlchemyParkingSpotRepository(SqlAlchemyCrudRepository[ParkingSpot]):
    def __init__(self, session: Session) -> None:
        super().__init__(session, ParkingSpot)

    @_guarded("get_by_code")
    def get_by_code(self, code: str) -> ParkingSpot | None:
        self.logger.debug("get_by_code code=%s", code)
        statement = (
            select(ParkingSpot)
            .where(ParkingSpot.code == code)
            .options(joinedload(ParkingSpot.zone), joinedload(ParkingSpot.floor))
        )
        return self.session.scalars(statement).unique().one_or_none()

    @_guarded("list_for_facility")
    def list_for_facility(self, facility_id: str) -> list[ParkingSpot]:
        self.logger.debug("list_for_facility facility_id=%s", facility_id)
        statement = (
            select(ParkingSpot)
            .join(Floor, ParkingSpot.floor_id == Floor.id)
            .where(Floor.facility_id == facility_id)
            .order_by(Floor.level_index, ParkingSpot.row, ParkingSpot.slot_index)
            .options(joinedload(ParkingSpot.zone), joinedload(ParkingSpot.floor))
        )
        return list(self.session.scalars(statement).unique())

    @_guarded("list_for_floor")
    def list_for_floor(self, floor_id: str) -> list[ParkingSpot]:
        self.logger.debug("list_for_floor floor_id=%s", floor_id)
        statement = (
            select(ParkingSpot)
            .where(ParkingSpot.floor_id == floor_id)
            .order_by(ParkingSpot.row, ParkingSpot.slot_index)
            .options(joinedload(ParkingSpot.zone))
        )
        return list(self.session.scalars(statement).unique())

    @_guarded("list_for_zone")
    def list_for_zone(self, zone_id: str) -> list[ParkingSpot]:
        self.logger.debug("list_for_zone zone_id=%s", zone_id)
        statement = (
            select(ParkingSpot)
            .where(ParkingSpot.zone_id == zone_id)
            .order_by(ParkingSpot.slot_index)
            .options(joinedload(ParkingSpot.floor))
        )
        return list(self.session.scalars(statement).unique())
