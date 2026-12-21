"""In-memory repositories for service tests.

They implement the methods the services call and can roll a transaction
back to the state captured when the unit of work opened.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime

from repositories.contracts import Page
from services.exceptions import ConstraintConflict


def _entity_graph(roots):
    """Visit related objects too, retaining their identity across rollback."""
    seen = set()
    entities = []

    def visit(value):
        if id(value) in seen:
            return
        seen.add(id(value))
        if isinstance(value, dict):
            for key, item in value.items():
                visit(key)
                visit(item)
        elif isinstance(value, (list, tuple, set, frozenset)):
            for item in value:
                visit(item)
        elif hasattr(value, "__dict__"):
            entities.append(value)
            for item in vars(value).values():
                visit(item)

    for root in roots:
        visit(root)
    return entities


class _Rows:
    def __init__(self) -> None:
        self.by_id: dict[str, object] = {}

    def add(self, entity):
        self.by_id[entity.id] = entity
        return entity

    def get(self, entity_id: str):
        return self.by_id.get(entity_id)

    def values(self):
        return list(self.by_id.values())


class MemoryRepositories:
    def __init__(self) -> None:
        self.facilities = _Rows()
        self.settings = _Rows()
        self.spots = _Rows()
        self.vehicles = _Rows()
        self.sessions = _Rows()
        self.reservations = _Rows()
        self.gate_activities = _Rows()
        self.locks: list[tuple[str, str]] = []
        self._settings_by_facility: dict[str, object] = {}

    def mark(self) -> dict:
        rows = {
            name: dict(value.by_id)
            for name, value in vars(self).items()
            if isinstance(value, _Rows)
        }
        entities = _entity_graph(
            entity for values in rows.values() for entity in values.values()
        )
        # Copy mutable containers, but never clone a related domain object.
        memo = {id(entity): entity for entity in entities}
        return {
            "rows": rows,
            "entities": [
                (entity, deepcopy(vars(entity), memo)) for entity in entities
            ],
            "settings_by_facility": dict(self._settings_by_facility),
        }

    def revert(self, mark: dict) -> None:
        memo = {id(entity): entity for entity, _data in mark["entities"]}
        for entity, data in mark["entities"]:
            restored = deepcopy(data, memo)
            for key in set(vars(entity)) - set(restored):
                delattr(entity, key)
            for key, value in restored.items():
                setattr(entity, key, value)
        for name, snapshot in mark["rows"].items():
            rows = getattr(self, name)
            rows.by_id.clear()
            rows.by_id.update(snapshot)
        self._settings_by_facility = dict(mark["settings_by_facility"])

    def accept(self) -> None:
        return None


class MemoryUnitOfWork:
    def __init__(self, repositories: MemoryRepositories, *, fail_commit: bool = False) -> None:
        self.repositories = _Facade(repositories)
        self.fail_commit = fail_commit
        self.committed = False
        self.rolled_back = False
        self._mark = None
        self._store = repositories

    def __enter__(self) -> MemoryUnitOfWork:
        self._mark = self._store.mark()
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if exc_type is not None:
            self.rollback()

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        if self.fail_commit:
            raise ConstraintConflict("The operation conflicts with existing data.")
        self._store.accept()
        self.committed = True

    def rollback(self) -> None:
        if self._mark is not None:
            self._store.revert(self._mark)
        self.rolled_back = True


class _Facade:
    """Match the Repositories object the services expect."""

    def __init__(self, store: MemoryRepositories) -> None:
        self.facilities = _Facilities(store)
        self.settings = _Settings(store)
        self.spots = _Spots(store)
        self.vehicles = _Vehicles(store)
        self.sessions = _Sessions(store)
        self.reservations = _Reservations(store)
        self.gate_activities = _GateActivities(store)


class _Facilities:
    def __init__(self, store: MemoryRepositories) -> None:
        self._store = store

    def get(self, entity_id: str):
        return self._store.facilities.get(entity_id)


class _Settings:
    def __init__(self, store: MemoryRepositories) -> None:
        self._store = store

    def get_for_facility(self, facility_id: str):
        return self._store._settings_by_facility.get(facility_id)

    def apply_changes(self, settings, **changes):
        for name, value in changes.items():
            if value is not None:
                setattr(settings, name, value)
        return settings


class _Spots:
    def __init__(self, store: MemoryRepositories) -> None:
        self._store = store

    def get(self, entity_id: str):
        return self._store.spots.get(entity_id)

    def get_by_code(self, code: str):
        return next((spot for spot in self._store.spots.values() if spot.code == code), None)

    def get_for_update(self, entity_id: str):
        self._store.locks.append(("spot", entity_id))
        return self.get(entity_id)

    def list_for_facility(self, facility_id: str):
        rows = [
            spot
            for spot in self._store.spots.values()
            if spot.floor is not None and spot.floor.facility_id == facility_id
        ]
        return sorted(rows, key=lambda spot: (spot.floor.level_index, spot.row, spot.slot_index, spot.id))


class _Vehicles:
    def __init__(self, store: MemoryRepositories) -> None:
        self._store = store

    def get(self, entity_id: str):
        return self._store.vehicles.get(entity_id)

    def get_by_plate(self, plate_number: str):
        return next(
            (vehicle for vehicle in self._store.vehicles.values() if vehicle.plate_number == plate_number),
            None,
        )

    def get_for_update(self, entity_id: str):
        self._store.locks.append(("vehicle", entity_id))
        return self.get(entity_id)

    def add(self, entity):
        return self._store.vehicles.add(entity)


class _Sessions:
    def __init__(self, store: MemoryRepositories) -> None:
        self._store = store

    def get(self, entity_id: str):
        return self._store.sessions.get(entity_id)

    def add(self, entity):
        return self._store.sessions.add(entity)

    def list_active(self):
        rows = [session for session in self._store.sessions.values() if session.ended_at is None]
        return sorted(rows, key=lambda session: (session.started_at, session.id))

    def get_active_for_spot(self, spot_id: str):
        return next(
            (
                session
                for session in self.list_active()
                if session.spot_id == spot_id
            ),
            None,
        )

    def list_for_vehicle(self, vehicle_id: str):
        rows = [session for session in self._store.sessions.values() if session.vehicle_id == vehicle_id]
        return sorted(rows, key=lambda session: (session.started_at, session.id))

    def list_overlapping_interval(self, start: datetime, end: datetime):
        rows = []
        for session in self._store.sessions.values():
            if session.started_at < end and (session.ended_at is None or session.ended_at > start):
                rows.append(session)
        return sorted(rows, key=lambda session: (session.started_at, session.id))


class _Reservations:
    def __init__(self, store: MemoryRepositories) -> None:
        self._store = store

    def get(self, entity_id: str):
        return self._store.reservations.get(entity_id)

    def add(self, entity):
        return self._store.reservations.add(entity)

    def list_filtered(
        self,
        *,
        status: str | None = None,
        spot_id: str | None = None,
        vehicle_id: str | None = None,
        range_start: datetime | None = None,
        range_end: datetime | None = None,
        include_cancelled: bool = True,
    ):
        rows = []
        for reservation in self._store.reservations.values():
            if status is not None and reservation.status != status:
                continue
            if status is None and not include_cancelled and reservation.status == "Cancelled":
                continue
            if spot_id is not None and reservation.spot_id != spot_id:
                continue
            if vehicle_id is not None and reservation.vehicle_id != vehicle_id:
                continue
            if range_start is not None and reservation.ends_at <= range_start:
                continue
            if range_end is not None and reservation.starts_at >= range_end:
                continue
            rows.append(reservation)
        return sorted(rows, key=lambda reservation: (reservation.starts_at, reservation.id))

    def list_overlapping(self, spot_id: str, starts_at: datetime, ends_at: datetime, *, include_cancelled: bool = False):
        return self.list_filtered(
            spot_id=spot_id,
            range_start=starts_at,
            range_end=ends_at,
            include_cancelled=include_cancelled,
        )

    def list_covering(self, moment: datetime, *, spot_id: str | None = None, vehicle_id: str | None = None):
        rows = [
            reservation
            for reservation in self._store.reservations.values()
            if reservation.status != "Cancelled"
            and reservation.starts_at <= moment < reservation.ends_at
            and (spot_id is None or reservation.spot_id == spot_id)
            and (vehicle_id is None or reservation.vehicle_id == vehicle_id)
        ]
        return sorted(rows, key=lambda reservation: (reservation.starts_at, reservation.id))


class _GateActivities:
    def __init__(self, store: MemoryRepositories) -> None:
        self._store = store

    def add(self, entity):
        return self._store.gate_activities.add(entity)

    def list_page(
        self,
        *,
        spot_id: str | None = None,
        vehicle_id: str | None = None,
        direction: str | None = None,
        status: str | None = None,
        occurred_from: datetime | None = None,
        occurred_to: datetime | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> Page:
        rows = []
        for activity in self._store.gate_activities.values():
            if spot_id is not None and activity.spot_id != spot_id:
                continue
            if vehicle_id is not None and activity.vehicle_id != vehicle_id:
                continue
            if direction is not None and activity.direction != direction:
                continue
            if status is not None and activity.status != status:
                continue
            if occurred_from is not None and activity.occurred_at < occurred_from:
                continue
            if occurred_to is not None and activity.occurred_at >= occurred_to:
                continue
            rows.append(activity)
        rows.sort(key=lambda activity: (activity.occurred_at, activity.id), reverse=True)
        return Page(items=rows[offset : offset + limit], total=len(rows), limit=limit, offset=offset)


def add_settings(store: MemoryRepositories, settings) -> None:
    store.settings.add(settings)
    store._settings_by_facility[settings.facility_id] = settings
