"""Public persistence ports. Importing these contracts requires only stdlib/domain."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Generic, Protocol, TypeVar

from domain import (
    AuthSession, Facility, FacilitySettings, Floor, GateActivity, ParkingSession,
    ParkingSpot, ParkingZone, Reservation, ReservationRequest, User, Vehicle,
)

T = TypeVar("T")


@dataclass(frozen=True)
class Page(Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class CrudRepository(Protocol[T]):
    def get(self, entity_id: str) -> T | None: ...
    def list(self, *, limit: int | None = None, offset: int = 0) -> Sequence[T]: ...
    def add(self, entity: T) -> T: ...
    def delete(self, entity: T) -> None: ...


class FacilityRepository(CrudRepository[Facility], Protocol):
    def get_with_children(self, facility_id: str) -> Facility | None: ...
    def get_for_update(self, entity_id: str) -> Facility | None: ...


class FacilitySettingsRepository(CrudRepository[FacilitySettings], Protocol):
    def get_for_facility(self, facility_id: str) -> FacilitySettings | None: ...
    def apply_changes(
        self, settings: FacilitySettings, *,
        hourly_rate: Decimal | None = None,
        daily_max_rate: Decimal | None = None,
        grace_period_minutes: int | None = None,
        ev_surcharge: Decimal | None = None,
        high_occupancy_alert: bool | None = None,
        reservation_overstay_alert: bool | None = None,
        space_fault_alert: bool | None = None,
    ) -> FacilitySettings: ...


class FloorRepository(CrudRepository[Floor], Protocol):
    def list_for_facility(self, facility_id: str) -> Sequence[Floor]: ...
    def get_by_code(self, facility_id: str, code: str) -> Floor | None: ...


class ZoneRepository(CrudRepository[ParkingZone], Protocol):
    def list_for_floor(self, floor_id: str) -> Sequence[ParkingZone]: ...
    def get_by_code(self, code: str) -> ParkingZone | None: ...


class ParkingSpotRepository(CrudRepository[ParkingSpot], Protocol):
    def get_by_code(self, code: str) -> ParkingSpot | None: ...
    def get_for_update(self, entity_id: str) -> ParkingSpot | None: ...
    def list_for_facility(self, facility_id: str) -> Sequence[ParkingSpot]: ...
    def list_for_floor(self, floor_id: str) -> Sequence[ParkingSpot]: ...
    def list_for_zone(self, zone_id: str) -> Sequence[ParkingSpot]: ...


class VehicleRepository(CrudRepository[Vehicle], Protocol):
    def get_by_plate(self, plate_number: str) -> Vehicle | None: ...
    def get_for_update(self, entity_id: str) -> Vehicle | None: ...


class ParkingSessionRepository(CrudRepository[ParkingSession], Protocol):
    def list_active(self) -> Sequence[ParkingSession]: ...
    def get_active_for_spot(self, spot_id: str) -> ParkingSession | None: ...
    def list_for_spot(self, spot_id: str) -> Sequence[ParkingSession]: ...
    def list_for_vehicle(self, vehicle_id: str) -> Sequence[ParkingSession]: ...
    def list_overlapping_interval(self, start: datetime, end: datetime) -> Sequence[ParkingSession]: ...


class ReservationRepository(CrudRepository[Reservation], Protocol):
    def list_filtered(
        self, *, status: str | None = None, spot_id: str | None = None,
        vehicle_id: str | None = None, range_start: datetime | None = None,
        range_end: datetime | None = None, include_cancelled: bool = True,
    ) -> Sequence[Reservation]: ...
    def list_overlapping(
        self, spot_id: str, starts_at: datetime, ends_at: datetime, *,
        include_cancelled: bool = False,
    ) -> Sequence[Reservation]: ...
    def list_covering(
        self, moment: datetime, *, spot_id: str | None = None,
        vehicle_id: str | None = None,
    ) -> Sequence[Reservation]: ...


class ReservationRequestRepository(CrudRepository[ReservationRequest], Protocol):
    def get_for_update(self, entity_id: str) -> ReservationRequest | None: ...
    def list_for_facility(self, facility_id: str) -> Sequence[ReservationRequest]: ...
    def pending_for_vehicle(self, facility_id: str, vehicle_id: str) -> ReservationRequest | None: ...
    def count_pending(self, facility_id: str) -> int: ...


class GateActivityRepository(CrudRepository[GateActivity], Protocol):
    def list_page(
        self, *, spot_id: str | None = None, vehicle_id: str | None = None,
        direction: str | None = None, status: str | None = None,
        occurred_from: datetime | None = None, occurred_to: datetime | None = None,
        limit: int = 20, offset: int = 0,
    ) -> Page[GateActivity]: ...


class UserRepository(CrudRepository[User], Protocol):
    def get_by_email(self, email: str) -> User | None: ...
    def get_for_update(self, entity_id: str) -> User | None: ...


class AuthSessionRepository(CrudRepository[AuthSession], Protocol):
    pass


@dataclass(frozen=True)
class Repositories:
    """Domain-facing repository bundle for one unit of work."""

    facilities: FacilityRepository
    settings: FacilitySettingsRepository
    floors: FloorRepository
    zones: ZoneRepository
    spots: ParkingSpotRepository
    vehicles: VehicleRepository
    sessions: ParkingSessionRepository
    reservations: ReservationRepository
    reservation_requests: ReservationRequestRepository
    gate_activities: GateActivityRepository
    users: UserRepository
    auth_sessions: AuthSessionRepository


__all__ = [
    "Page", "CrudRepository", "FacilityRepository", "FacilitySettingsRepository",
    "FloorRepository", "ZoneRepository", "ParkingSpotRepository",
    "VehicleRepository", "ParkingSessionRepository", "ReservationRepository",
    "ReservationRequestRepository", "GateActivityRepository", "UserRepository",
    "AuthSessionRepository", "Repositories",
]
