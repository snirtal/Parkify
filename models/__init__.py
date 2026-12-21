"""Data structures; relational exports are loaded only by persistence callers."""

from models.health import HealthStatus

__all__ = [
    "AuthSession",
    "Facility",
    "FacilitySettings",
    "Floor",
    "GateActivity",
    "HealthStatus",
    "ParkingSession",
    "ParkingSpot",
    "ParkingZone",
    "Reservation",
    "ReservationRequest",
    "User",
    "Vehicle",
]


def __getattr__(name: str):
    if name in __all__ and name != "HealthStatus":
        from models import orm

        return getattr(orm, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
