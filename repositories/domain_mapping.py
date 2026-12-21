"""SQLAlchemy adapter for the plain domain ports.

One facade/mapper belongs to one unit of work. Call ``mapper.sync()`` immediately
before the UOW's flush/commit and ``mapper.reset()`` after its rollback. Repository
calls also sync before delegating, preserving the session's autoflush policy.
Neither mapping nor repositories commit, roll back, or acquire additional locks.

Only service-facing relationships are hydrated. Reverse ORM collections are not
domain aggregates and are deliberately not traversed or synchronized. Relationship
assignments are translated to scalar FKs, never assigned to SQLAlchemy relationships;
an explicitly changed FK wins over a stale relationship.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from functools import wraps
from typing import Any, Generic, TypeVar, cast

from sqlalchemy import inspect
from sqlalchemy.orm import Session, attributes

from domain import entities as domain
from models import orm
from repositories.contracts import Page, Repositories
from repositories.factory import SqlAlchemyRepositories, build_repositories

T = TypeVar("T", bound=domain.Entity)

_MODELS = {
    domain.Facility: orm.Facility,
    domain.FacilitySettings: orm.FacilitySettings,
    domain.Floor: orm.Floor,
    domain.ParkingZone: orm.ParkingZone,
    domain.ParkingSpot: orm.ParkingSpot,
    domain.Vehicle: orm.Vehicle,
    domain.ParkingSession: orm.ParkingSession,
    domain.Reservation: orm.Reservation,
    domain.GateActivity: orm.GateActivity,
    domain.ReservationRequest: orm.ReservationRequest,
    domain.User: orm.User,
    domain.AuthSession: orm.AuthSession,
}
_ENTITIES = {model: entity for entity, model in _MODELS.items()}

# name -> (local foreign key, target ORM class). A None FK is a read-only
# aggregate edge; scalar FK changes are authoritative for all other edges.
_RELATIONSHIPS = {
    domain.Facility: {
        "settings": (None, orm.FacilitySettings),
        "floors": (None, orm.Floor),
    },
    domain.Floor: {"zones": (None, orm.ParkingZone)},
    domain.ParkingZone: {"floor": ("floor_id", orm.Floor)},
    domain.ParkingSpot: {
        "floor": ("floor_id", orm.Floor), "zone": ("zone_id", orm.ParkingZone),
    },
    domain.ParkingSession: {
        "spot": ("spot_id", orm.ParkingSpot), "vehicle": ("vehicle_id", orm.Vehicle),
    },
    domain.Reservation: {
        "spot": ("spot_id", orm.ParkingSpot), "vehicle": ("vehicle_id", orm.Vehicle),
    },
    domain.GateActivity: {
        "spot": ("spot_id", orm.ParkingSpot), "vehicle": ("vehicle_id", orm.Vehicle),
        "reservation": ("reservation_id", orm.Reservation),
    },
    domain.ReservationRequest: {
        "vehicle": ("vehicle_id", orm.Vehicle),
        "reservation": ("reservation_id", orm.Reservation),
        "decided_by": ("decided_by_user_id", orm.User),
    },
    domain.AuthSession: {"user": ("user_id", orm.User)},
}
_COLUMNS = {
    entity: tuple(column.key for column in inspect(model).column_attrs)
    for entity, model in _MODELS.items()
}
_MISSING = object()


@dataclass
class _Entry:
    entity: domain.Entity
    row: Any
    scalars: dict[str, Any]
    relationships: dict[str, Any]
    written: set[str] = field(default_factory=set)
    deleted: bool = False


class DomainMapper:
    """Per-UOW identity map and scalar change tracker, with no transaction ownership."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self._by_key: dict[tuple[type, str], _Entry] = {}
        self._by_entity: dict[domain.Entity, _Entry] = {}
        self._by_row: dict[int, _Entry] = {}
        self._hydrating: set[int] = set()

    def reset(self) -> None:
        """Discard tracking after rollback/end of UOW; old objects are now detached."""
        self._by_key.clear()
        self._by_entity.clear()
        self._by_row.clear()
        self._hydrating.clear()

    rollback = reset

    def _register(self, entity: domain.Entity, row: Any) -> _Entry:
        key = (type(entity), entity.id)
        if entity.id is not None and key in self._by_key:
            raise ValueError(f"Another {type(entity).__name__} with this id is already tracked")
        entry = _Entry(
            entity, row,
            {name: getattr(entity, name) for name in _COLUMNS[type(entity)]},
            {name: getattr(entity, name) for name in _RELATIONSHIPS.get(type(entity), {})},
        )
        self._by_entity[entity] = entry
        self._by_row[id(row)] = entry
        if entity.id is not None:
            self._by_key[key] = entry
        return entry

    def to_domain(self, row: Any) -> Any:
        """Convert ORM rows, sequences, and pages without leaking ORM instances."""
        if row is None:
            return None
        if isinstance(row, Page):
            return Page(
                items=[self.to_domain(item) for item in row.items],
                total=row.total, limit=row.limit, offset=row.offset,
            )
        if isinstance(row, (list, tuple)):
            return [self.to_domain(item) for item in row]
        entity_type = _ENTITIES.get(type(row))
        if entity_type is None:
            if isinstance(row, domain.Entity):
                return row
            return row  # scalar repository results, e.g. count_pending
        entry = self._by_row.get(id(row))
        if entry is None:
            key = (entity_type, row.id)
            entry = self._by_key.get(key) if row.id is not None else None
            if entry is None:
                entity = entity_type(
                    **{name: getattr(row, name) for name in _COLUMNS[entity_type]}
                )
                entry = self._register(entity, row)
            else:
                # Session identity is normally stable; retaining the domain identity
                # also supports refreshed/replaced rows supplied by a concrete adapter.
                self._by_row.pop(id(entry.row), None)
                entry.row = row
                self._by_row[id(row)] = entry
        entity = entry.entity
        if id(row) in self._hydrating or entry.deleted:
            return entity
        self._hydrating.add(id(row))
        try:
            with self.session.no_autoflush:
                for name in _COLUMNS[entity_type]:
                    # A refreshed/locked row may update unchanged fields, but must
                    # never overwrite an unsynchronized business mutation.
                    if name not in entry.written and getattr(entity, name) == entry.scalars[name]:
                        value = getattr(row, name)
                        setattr(entity, name, value)
                        entry.scalars[name] = value
                for name, (fk, target) in _RELATIONSHIPS.get(entity_type, {}).items():
                    if getattr(entity, name) is not entry.relationships[name]:
                        continue
                    if fk is None:
                        related = getattr(row, name)
                    else:
                        related = self._related_row(row, name, target, getattr(entity, fk))
                    value = self.to_domain(related)
                    setattr(entity, name, value)
                    entry.relationships[name] = value
        finally:
            self._hydrating.remove(id(row))
        return entity

    def _related_row(self, row: Any, name: str, target: type, foreign_id: str | None):
        if foreign_id is None:
            return None
        tracked = self._by_key.get((_ENTITIES[target], foreign_id))
        if tracked is not None and not tracked.deleted:
            return tracked.row
        related = row.__dict__.get(name, _MISSING)
        if related is not _MISSING and related is not None and related.id == foreign_id:
            return related
        # A stale loaded relationship is not authoritative after an FK-only edit.
        # session.get is an ordinary identity-map/read operation, never FOR UPDATE.
        for pending in self.session.new:
            if type(pending) is target and pending.id == foreign_id:
                return pending
        if inspect(row).session is not None:
            return self.session.get(target, foreign_id)
        return None

    def to_orm(self, entity: T) -> Any:
        """Get/create the backing ORM row; sparse None values leave defaults intact."""
        if type(entity) in _ENTITIES:
            # Persistence-only compatibility. The public port accepts domain entities.
            self.to_domain(entity)
            return entity
        entry = self._by_entity.get(entity)
        if entry is not None:
            return entry.row
        entity_type = type(entity)
        if entity_type not in _MODELS:
            raise TypeError(f"Unsupported domain entity: {entity_type.__name__}")
        if entity.id is not None and (entity_type, entity.id) in self._by_key:
            raise ValueError(f"Another {entity_type.__name__} with this id is already tracked")
        # IDs are supplied by the application's ID factory. No database lookup or
        # merge here: add must retain this exact domain object and stage one insert.
        values = {
            name: value for name in _COLUMNS[entity_type]
            if (value := getattr(entity, name)) is not None
        }
        row = _MODELS[entity_type](**values)
        entry = self._register(entity, row)
        for name, (fk, _) in _RELATIONSHIPS.get(entity_type, {}).items():
            related = getattr(entity, name)
            if fk is not None and related is not None and getattr(entity, fk) is None:
                setattr(entity, fk, related.id)
                setattr(row, fk, related.id)
                entry.scalars[fk] = related.id
        return row

    def sync(self) -> None:
        """Copy changed domain scalars to ORM, without flushing or committing.

        Changed scalar foreign keys beat stale domain/ORM relationship values.
        Unchanged scalars are never written, preserving refreshed values and DB
        defaults. Read-only aggregate collections are never cascaded back.
        """
        with self.session.no_autoflush:
            for entry in list(self._by_entity.values()):
                if entry.deleted:
                    continue
                entity, row = entry.entity, entry.row
                relationships = _RELATIONSHIPS.get(type(entity), {})
                for name, (fk, _) in relationships.items():
                    if fk is None:
                        continue
                    related = getattr(entity, name)
                    if (
                        related is not entry.relationships[name]
                        and getattr(entity, fk) == entry.scalars[fk]
                    ):
                        setattr(entity, fk, related.id if related is not None else None)
                changed = {
                    name for name in _COLUMNS[type(entity)]
                    if getattr(entity, name) != entry.scalars[name]
                    or (
                        name in entry.written
                        and getattr(row, name) != getattr(entity, name)
                    )
                }
                if "id" in changed:
                    raise ValueError("A tracked domain entity's id cannot be changed")
                for name in changed:
                    value = getattr(entity, name)
                    setattr(row, name, value)
                    entry.scalars[name] = value
                    entry.written.add(name)
                for name, (fk, target) in relationships.items():
                    if fk is None:
                        continue
                    foreign_id = getattr(entity, fk)
                    related = getattr(entity, name)
                    if fk in changed:
                        tracked = self._by_key.get((_ENTITIES[target], foreign_id))
                        target_row = tracked.row if tracked is not None else None
                        # Bypass ORM relationship history: an old relationship
                        # assignment must not undo the explicitly changed FK at flush.
                        attributes.set_committed_value(row, name, target_row)
                        if related is None or related.id != foreign_id:
                            related = tracked.entity if tracked is not None else None
                            setattr(entity, name, related)
                    entry.relationships[name] = getattr(entity, name)

    def accept_flush(self) -> None:
        """A successful flush makes row values the new change-tracking baseline.

        Previously written fields must become refreshable again; otherwise a
        later lock/read could reapply a stale value over a refreshed ORM row.
        This also hydrates generated timestamps and database defaults.
        """
        with self.session.no_autoflush:
            for entry in list(self._by_entity.values()):
                if entry.deleted:
                    continue
                entry.written.clear()
                for name in _COLUMNS[type(entry.entity)]:
                    value = getattr(entry.row, name)
                    setattr(entry.entity, name, value)
                    entry.scalars[name] = value

    def forget(self, entity: domain.Entity) -> None:
        """Stop syncing a staged deletion (keep identity until the UOW ends)."""
        entry = self._by_entity.get(entity)
        if entry is not None:
            entry.deleted = True


class _DomainRepository(Generic[T]):
    """Shared adaptation; only explicitly declared port methods are exposed."""

    def __init__(self, concrete: Any, mapper: DomainMapper, contract: type) -> None:
        self._concrete = concrete
        self._mapper = mapper
        self._methods = {
            name for base in contract.__mro__ for name, value in vars(base).items()
            if not name.startswith("_") and callable(value)
        }

    def get(self, entity_id: str) -> T | None:
        return self._call("get", entity_id)

    def list(self, *, limit: int | None = None, offset: int = 0) -> list[T]:
        return self._call("list", limit=limit, offset=offset)

    def add(self, entity: T) -> T:
        self._mapper.sync()
        row = self._mapper.to_orm(entity)
        self._concrete.add(row)
        # Do not hydrate new instances: omitted ORM defaults must remain omitted
        # until flush and the exact caller-provided identity must be returned.
        if isinstance(entity, domain.Entity):
            return entity
        return self._mapper.to_domain(row)

    def delete(self, entity: T) -> None:
        self._mapper.sync()
        row = self._mapper.to_orm(entity)
        self._concrete.delete(row)
        tracked = self._mapper.to_domain(row)
        self._mapper.forget(tracked)

    def _call(self, name: str, *args, **kwargs):
        self._mapper.sync()
        original_args, original_kwargs = args, kwargs
        # apply_changes is the only special operation taking an entity argument.
        args = tuple(
            self._mapper.to_orm(value) if isinstance(value, domain.Entity) else value
            for value in args
        )
        kwargs = {
            key: self._mapper.to_orm(value) if isinstance(value, domain.Entity) else value
            for key, value in kwargs.items()
        }
        result = getattr(self._concrete, name)(*args, **kwargs)
        if name == "apply_changes":
            settings = (
                original_args[0] if original_args else original_kwargs.get("settings")
            )
            if isinstance(settings, domain.FacilitySettings):
                # This command intentionally changes the ORM row. Adopt its
                # supplied values even when this field was edited earlier in
                # the same UOW (normal query refreshes must not do that).
                for key, value in original_kwargs.items():
                    if key != "settings" and value is not None:
                        setattr(settings, key, value)
        return self._mapper.to_domain(result)

    def __getattr__(self, name: str):
        if name not in self._methods:
            raise AttributeError(name)
        concrete_method = getattr(self._concrete, name)

        @wraps(concrete_method)
        def adapted(*args, **kwargs):
            return self._call(name, *args, **kwargs)

        return adapted


class DomainRepositoryFacade:
    """Wrap one concrete bundle with a single shared DomainMapper.

    ``repositories`` implements the public, domain-only ``Repositories`` bundle.
    No session events are installed: transaction integration stays explicit in UOW.
    """

    def __init__(
        self,
        session: Session,
        concrete: SqlAlchemyRepositories | None = None,
    ) -> None:
        self.mapper = DomainMapper(session)
        concrete = build_repositories(session) if concrete is None else concrete
        # Field annotations resolve to the canonical runtime Protocol classes.
        from typing import get_type_hints

        contracts = get_type_hints(Repositories)
        self.repositories = Repositories(**{
            field.name: cast(Any, _DomainRepository(
                getattr(concrete, field.name), self.mapper, contracts[field.name],
            ))
            for field in fields(Repositories)
        })


def build_domain_repositories(
    session: Session,
    concrete: SqlAlchemyRepositories | None = None,
) -> DomainRepositoryFacade:
    """Build the domain facade; retain its mapper at the UOW boundary."""
    return DomainRepositoryFacade(session, concrete)


__all__ = ["DomainMapper", "DomainRepositoryFacade", "build_domain_repositories"]
