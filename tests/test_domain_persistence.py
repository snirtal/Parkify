"""Persistence-boundary regressions, using only the isolated test database."""

from datetime import datetime

from sqlalchemy import select, update

from domain.entities import ParkingSpot, Reservation, Vehicle
from models import orm
from repositories.seed import seed_database
from repositories.unit_of_work import SqlAlchemyUnitOfWork


def test_repository_returns_uninstrumented_domain_identity(db_session):
    seed_database(db_session)
    with SqlAlchemyUnitOfWork(db_session) as uow:
        spot = uow.repositories.spots.get_by_code("P-210")
        assert isinstance(spot, ParkingSpot)
        assert not isinstance(spot, orm.ParkingSpot)
        assert not hasattr(spot, "_sa_instance_state")
        assert spot is uow.repositories.spots.get(spot.id)
        assert spot.floor.id == spot.floor_id
        assert spot.zone.id == spot.zone_id
        assert not hasattr(spot.floor, "_sa_instance_state")
        uow.rollback()


def test_domain_scalar_mutations_flush_and_rollback_together(db_session):
    seed_database(db_session)
    with SqlAlchemyUnitOfWork(db_session) as uow:
        facility = uow.repositories.facilities.get("facility-skyline")
        settings = uow.repositories.settings.get_for_facility(facility.id)
        original_name = facility.name
        original_grace = settings.grace_period_minutes
        facility.name = "Domain Transaction Hub"
        settings.grace_period_minutes = original_grace + 1
        uow.flush()
        assert db_session.get(orm.Facility, facility.id).name == facility.name
        assert db_session.get(orm.FacilitySettings, settings.id).grace_period_minutes == original_grace + 1
        uow.rollback()
    assert db_session.get(orm.Facility, "facility-skyline").name == original_name
    assert db_session.scalar(
        select(orm.FacilitySettings).where(orm.FacilitySettings.facility_id == "facility-skyline")
    ).grace_period_minutes == original_grace


def test_domain_foreign_key_update_is_not_overwritten_by_stale_relationship(db_session):
    seed_database(db_session)
    with SqlAlchemyUnitOfWork(db_session) as uow:
        first = uow.repositories.spots.get_by_code("P-210")
        second = uow.repositories.spots.get_by_code("P-209")
        vehicle = uow.repositories.vehicles.add(Vehicle(id="veh-domain-map", plate_number="MAP-101"))
        reservation = uow.repositories.reservations.add(
            Reservation(
                id="res-domain-map",
                spot_id=first.id,
                vehicle_id=vehicle.id,
                starts_at=datetime(2030, 1, 1, 9),
                ends_at=datetime(2030, 1, 1, 10),
                status="Scheduled",
                is_seeded=False,
            )
        )
        reservation.spot = first
        reservation.vehicle = vehicle
        uow.flush()
        assert db_session.get(orm.Reservation, reservation.id).spot_id == first.id
        reservation.spot_id = second.id
        uow.flush()
        assert db_session.get(orm.Reservation, reservation.id).spot_id == second.id
        assert uow.repositories.reservations.get(reservation.id).spot.code == second.code
        uow.rollback()


def test_domain_inserts_preserve_database_defaults(db_session):
    seed_database(db_session)
    with SqlAlchemyUnitOfWork(db_session) as uow:
        vehicle = Vehicle(id="veh-domain-defaults", plate_number="MAP-102")
        assert uow.repositories.vehicles.add(vehicle) is vehicle
        uow.flush()
        row = db_session.get(orm.Vehicle, vehicle.id)
        assert row.created_at is not None
        assert row.updated_at is not None
        assert row.model is None
        assert not hasattr(vehicle, "_sa_instance_state")
        uow.rollback()


def test_flushed_domain_changes_do_not_overwrite_refreshed_rows(db_session):
    seed_database(db_session)
    with SqlAlchemyUnitOfWork(db_session) as uow:
        vehicle = uow.repositories.vehicles.add(
            Vehicle(id="veh-domain-refresh", plate_number="MAP-103", driver_name="Original")
        )
        uow.flush()
        vehicle.driver_name = "Business edit"
        uow.flush()
        row = db_session.get(orm.Vehicle, vehicle.id)
        db_session.execute(
            update(orm.Vehicle)
            .where(orm.Vehicle.id == vehicle.id)
            .values(driver_name="Refreshed value")
            .execution_options(synchronize_session=False)
        )
        db_session.expire(row, ["driver_name"])
        refreshed = uow.repositories.vehicles.get(vehicle.id)
        assert refreshed is vehicle
        assert refreshed.driver_name == "Refreshed value"
        uow.flush()
        assert row.driver_name == "Refreshed value"
        uow.rollback()
