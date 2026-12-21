"""Plain mutable business entities, independent of persistence.

Sparse construction is intentional: absent values remain ``None`` until supplied
by the caller or hydrated by a repository. Database defaults belong to persistence,
not to these objects. Equality and hashing use object identity.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal


@dataclass(kw_only=True, eq=False)
class Entity:
    id: str | None = None
    created_at: datetime | None = None


@dataclass(kw_only=True, eq=False)
class TimestampedEntity(Entity):
    updated_at: datetime | None = None


@dataclass(kw_only=True, eq=False)
class Facility(TimestampedEntity):
    name: str | None = None
    address: str | None = None
    operating_hours: str | None = None
    simulated_date: date | None = None
    simulated_time: time | None = None
    snapshot_label: str | None = None
    settings: FacilitySettings | None = field(default=None, repr=False)
    floors: list[Floor] = field(default_factory=list, repr=False)


@dataclass(kw_only=True, eq=False)
class FacilitySettings(TimestampedEntity):
    facility_id: str | None = None
    hourly_rate: Decimal | None = None
    daily_max_rate: Decimal | None = None
    grace_period_minutes: int | None = None
    ev_surcharge: Decimal | None = None
    high_occupancy_alert: bool | None = None
    reservation_overstay_alert: bool | None = None
    space_fault_alert: bool | None = None
    facility: Facility | None = field(default=None, repr=False)


@dataclass(kw_only=True, eq=False)
class Floor(TimestampedEntity):
    facility_id: str | None = None
    code: str | None = None
    name: str | None = None
    level_index: int | None = None
    facility: Facility | None = field(default=None, repr=False)
    zones: list[ParkingZone] = field(default_factory=list, repr=False)


@dataclass(kw_only=True, eq=False)
class ParkingZone(TimestampedEntity):
    floor_id: str | None = None
    code: str | None = None
    name: str | None = None
    category: str | None = None
    dashboard_category: str | None = None
    accent: str | None = None
    floor: Floor | None = field(default=None, repr=False)


@dataclass(kw_only=True, eq=False)
class ParkingSpot(TimestampedEntity):
    floor_id: str | None = None
    zone_id: str | None = None
    code: str | None = None
    row: str | None = None
    slot_index: int | None = None
    bay_class: str | None = None
    hourly_rate: Decimal | None = None
    sensor_note: str | None = None
    maintenance_reason: str | None = None
    floor: Floor | None = field(default=None, repr=False)
    zone: ParkingZone | None = field(default=None, repr=False)


@dataclass(kw_only=True, eq=False)
class Vehicle(TimestampedEntity):
    plate_number: str | None = None
    model: str | None = None
    body_type: str | None = None
    color_hex: str | None = None
    accent_hex: str | None = None
    driver_name: str | None = None
    driver_initials: str | None = None


@dataclass(kw_only=True, eq=False)
class ParkingSession(TimestampedEntity):
    spot_id: str | None = None
    vehicle_id: str | None = None
    status: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    paid_until: datetime | None = None
    until_caption: str | None = None
    monitoring_label: str | None = None
    has_alert: bool | None = None
    alert_title: str | None = None
    alert_note: str | None = None
    spot: ParkingSpot | None = field(default=None, repr=False)
    vehicle: Vehicle | None = field(default=None, repr=False)


@dataclass(kw_only=True, eq=False)
class Reservation(TimestampedEntity):
    spot_id: str | None = None
    vehicle_id: str | None = None
    status: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_seeded: bool | None = None
    spot: ParkingSpot | None = field(default=None, repr=False)
    vehicle: Vehicle | None = field(default=None, repr=False)


@dataclass(kw_only=True, eq=False)
class GateActivity(TimestampedEntity):
    spot_id: str | None = None
    vehicle_id: str | None = None
    reservation_id: str | None = None
    occurred_at: datetime | None = None
    direction: str | None = None
    gate_name: str | None = None
    status: str | None = None
    duration_label: str | None = None
    spot: ParkingSpot | None = field(default=None, repr=False)
    vehicle: Vehicle | None = field(default=None, repr=False)
    reservation: Reservation | None = field(default=None, repr=False)


@dataclass(kw_only=True, eq=False)
class ReservationRequest(TimestampedEntity):
    facility_id: str | None = None
    vehicle_id: str | None = None
    bay_class: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    status: str | None = None
    reservation_id: str | None = None
    decided_by_user_id: str | None = None
    decided_at: datetime | None = None
    vehicle: Vehicle | None = field(default=None, repr=False)
    reservation: Reservation | None = field(default=None, repr=False)
    decided_by: User | None = field(default=None, repr=False)


@dataclass(kw_only=True, eq=False)
class User(Entity):
    email: str | None = None
    password_hash: str | None = field(default=None, repr=False)
    full_name: str | None = None
    role: str | None = None
    is_active: bool | None = None


@dataclass(kw_only=True, eq=False)
class AuthSession(Entity):
    user_id: str | None = None
    expires_at: datetime | None = None
    user: User | None = field(default=None, repr=False)


__all__ = [
    "Entity", "TimestampedEntity", "Facility", "FacilitySettings", "Floor",
    "ParkingZone", "ParkingSpot", "Vehicle", "ParkingSession", "Reservation",
    "GateActivity", "ReservationRequest", "User", "AuthSession",
]
