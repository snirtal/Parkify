"""Build the PostgreSQL repositories for one caller-owned session."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from repositories.auth_sessions import SqlAlchemyAuthSessionRepository
from repositories.contracts import Repositories
from repositories.facilities import (
    SqlAlchemyFacilityRepository,
    SqlAlchemyFacilitySettingsRepository,
)
from repositories.floors import SqlAlchemyFloorRepository
from repositories.gate_activities import SqlAlchemyGateActivityRepository
from repositories.reservations import SqlAlchemyReservationRepository
from repositories.reservation_requests import SqlAlchemyReservationRequestRepository
from repositories.sessions import SqlAlchemyParkingSessionRepository
from repositories.spots import SqlAlchemyParkingSpotRepository
from repositories.users import SqlAlchemyUserRepository
from repositories.vehicles import SqlAlchemyVehicleRepository
from repositories.zones import SqlAlchemyZoneRepository


@dataclass(frozen=True)
class SqlAlchemyRepositories:
    """Internal ORM repositories; wrap with DomainRepositoryFacade for services."""

    facilities: SqlAlchemyFacilityRepository
    settings: SqlAlchemyFacilitySettingsRepository
    floors: SqlAlchemyFloorRepository
    zones: SqlAlchemyZoneRepository
    spots: SqlAlchemyParkingSpotRepository
    vehicles: SqlAlchemyVehicleRepository
    sessions: SqlAlchemyParkingSessionRepository
    reservations: SqlAlchemyReservationRepository
    reservation_requests: SqlAlchemyReservationRequestRepository
    gate_activities: SqlAlchemyGateActivityRepository
    users: SqlAlchemyUserRepository
    auth_sessions: SqlAlchemyAuthSessionRepository


def build_repositories(session: Session) -> SqlAlchemyRepositories:
    """Inject one SQLAlchemy session into every repository."""
    return SqlAlchemyRepositories(
        facilities=SqlAlchemyFacilityRepository(session),
        settings=SqlAlchemyFacilitySettingsRepository(session),
        floors=SqlAlchemyFloorRepository(session),
        zones=SqlAlchemyZoneRepository(session),
        spots=SqlAlchemyParkingSpotRepository(session),
        vehicles=SqlAlchemyVehicleRepository(session),
        sessions=SqlAlchemyParkingSessionRepository(session),
        reservations=SqlAlchemyReservationRepository(session),
        reservation_requests=SqlAlchemyReservationRequestRepository(session),
        gate_activities=SqlAlchemyGateActivityRepository(session),
        users=SqlAlchemyUserRepository(session),
        auth_sessions=SqlAlchemyAuthSessionRepository(session),
    )
