"""Persistence boundaries and mapping-neutral transaction regressions."""

from __future__ import annotations

import ast
import subprocess
import sys
import textwrap
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_all_service_imports_respect_persistence_boundary() -> None:
    violations = []
    for path in sorted((ROOT / "services").rglob("*.py")):
        tree = ast.parse(path.read_text(), filename=str(path))
        package = ".".join(path.relative_to(ROOT).with_suffix("").parts[:-1])
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if node.level:
                    from importlib.util import resolve_name

                    module = resolve_name("." * node.level + module, package)
                modules = (
                    [f"{module}.{alias.name}" for alias in node.names]
                    if module in {"repositories", "models"}
                    else [module]
                )
            else:
                continue
            for module in modules:
                root = module.split(".", 1)[0]
                if root == "sqlalchemy":
                    violations.append((str(path.relative_to(ROOT)), node.lineno, module))
                elif root == "models" and module != "models.health":
                    violations.append((str(path.relative_to(ROOT)), node.lineno, module))
                elif root == "repositories" and module not in {
                    "repositories.contracts",
                    "repositories.exceptions",
                }:
                    violations.append((str(path.relative_to(ROOT)), node.lineno, module))
    assert not violations, f"Business services import persistence adapters: {violations}"


def test_business_services_run_without_sqlalchemy_in_fresh_process() -> None:
    script = textwrap.dedent(
        """
        import importlib.abc
        import runpy
        import sys

        blocked = (
            "sqlalchemy", "models.orm", "repositories.base",
            "repositories.factory", "repositories.unit_of_work",
            "repositories.domain_mapping",
        )
        def forbidden(name):
            return any(name == prefix or name.startswith(prefix + ".") for prefix in blocked)

        assert not any(forbidden(name) for name in sys.modules)
        class NoPersistence(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if forbidden(fullname):
                    raise AssertionError("Persistence import attempted: " + fullname)
                return None

        sys.meta_path.insert(0, NoPersistence())
        namespace = runpy.run_path(sys.argv[1])
        namespace["_exercise_business_services"]()
        assert not any(forbidden(name) for name in sys.modules)
        print("persistence-free workflows passed")
        """
    )
    result = subprocess.run(
        [sys.executable, "-c", script, str(Path(__file__).resolve())],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "persistence-free workflows passed" in result.stdout


def _domain_world():
    from datetime import datetime
    from decimal import Decimal

    from domain.entities import Facility, FacilitySettings, Floor, ParkingSpot, ParkingZone
    from tests.service_fakes import MemoryRepositories, add_settings

    moment = datetime(2026, 11, 25, 10)
    store = MemoryRepositories()
    facility = Facility(
        id="facility-memory",
        name="Memory Hub",
        address="1 Memory Street",
        operating_hours="24/7",
        simulated_date=moment.date(),
        simulated_time=moment.time(),
        snapshot_label="memory",
    )
    floor = Floor(
        id="floor-memory", facility_id=facility.id, code="M1", name="Memory deck", level_index=1
    )
    zone = ParkingZone(
        id="zone-memory", floor_id=floor.id, code="M-N", name="Memory north",
        category="Standard", dashboard_category="Standard", accent="blue",
    )
    settings = FacilitySettings(
        id="settings-memory", facility_id=facility.id,
        hourly_rate=Decimal("4.20"), daily_max_rate=Decimal("28.00"),
        grace_period_minutes=15, ev_surcharge=Decimal("0.60"),
        high_occupancy_alert=True, reservation_overstay_alert=True, space_fault_alert=True,
    )
    facility.settings = settings
    settings.facility = facility
    facility.floors = [floor]
    floor.facility = facility
    floor.zones = [zone]
    zone.floor = floor
    floor.spots = []
    zone.spots = []
    for index in range(2):
        spot = ParkingSpot(
            id=f"spot-memory-{index}", floor_id=floor.id, zone_id=zone.id,
            code=f"P-M{index}", row="north", slot_index=index, bay_class="Standard",
            hourly_rate=Decimal("4.20"), sensor_note="memory", maintenance_reason=None,
        )
        spot.floor = floor
        spot.zone = zone
        floor.spots.append(spot)
        zone.spots.append(spot)
        store.spots.add(spot)
    store.facilities.add(facility)
    add_settings(store, settings)
    return store, facility, moment


def _exercise_business_services() -> None:
    import importlib
    import pkgutil
    from datetime import timedelta
    from decimal import Decimal
    from itertools import count

    import services
    from services.exceptions import ConflictError
    from services.factory import build_services
    from services.support import FixedClock
    from tests.service_fakes import MemoryUnitOfWork

    # Import every service, not just modules reached by the factory today.
    for module in pkgutil.walk_packages(services.__path__, services.__name__ + "."):
        importlib.import_module(module.name)

    store, facility, moment = _domain_world()
    sequence = count(1)
    units = []

    def uow_factory():
        unit = MemoryUnitOfWork(store)
        units.append(unit)
        return unit

    business = build_services(
        uow_factory, clock=FixedClock(moment),
        ids=lambda prefix: f"{prefix}-memory-{next(sequence)}",
    )
    assert business.parking.summarize(facility.id).counts.available == 2
    entered = business.gate.record_entry(facility.id, "MEM-100", "P-M0")
    assert entered.session.status == "Active"
    assert entered.gate_event.direction == "entry"
    assert business.parking.summarize(facility.id).counts.occupied == 1
    exited = business.gate.record_exit(
        facility.id, session_id=entered.session.id, at=moment + timedelta(hours=2)
    )
    assert exited.session.status == "Completed"
    assert exited.gate_event.direction == "exit"
    assert exited.quote.amount == Decimal("8.40")
    assert business.parking.summarize(facility.id).counts.available == 2
    assert business.gate.list_activity(facility.id).total == 2

    created = business.reservations.create_reservation(
        facility.id, "BOOK-100", "P-M0", moment, moment + timedelta(hours=1)
    )
    assert created.effective_status == "Active"
    assert business.parking.summarize(facility.id).counts.reserved == 1
    changed = business.reservations.update_reservation(
        facility.id, created.id, spot_code="P-M1", plate_number="BOOK-200",
        ends_at=moment + timedelta(hours=2),
    )
    assert changed.spot_code == "P-M1"
    assert changed.plate_number == "BOOK-200"
    assert changed.ends_at == moment + timedelta(hours=2)
    cancelled = business.reservations.cancel_reservation(facility.id, created.id)
    assert cancelled.status == "Cancelled"
    assert business.parking.summarize(facility.id).counts.available == 2
    assert all(unit.committed for unit in units)

    before = {name: dict(getattr(store, name).by_id) for name in (
        "vehicles", "sessions", "reservations", "gate_activities"
    )}
    failed_units = []

    def failing_uow():
        unit = MemoryUnitOfWork(store, fail_commit=True)
        failed_units.append(unit)
        return unit

    failing = build_services(failing_uow, clock=FixedClock(moment))
    try:
        failing.gate.record_entry(facility.id, "ROLL-100", "P-M0")
    except ConflictError as exc:
        assert exc.code == "concurrent_update"
    else:
        raise AssertionError("A failed commit must reject the operation")
    assert failed_units[0].rolled_back
    assert not failed_units[0].committed
    for name, previous in before.items():
        current = getattr(store, name).by_id
        assert current.keys() == previous.keys()
        assert all(current[key] is entity for key, entity in previous.items())
    assert all(vehicle.plate_number != "ROLL-100" for vehicle in store.vehicles.values())
    assert business.parking.summarize(facility.id).counts.available == 2


def test_memory_rollback_restores_related_scalars_and_removes_new_attributes() -> None:
    import pytest

    from tests.service_fakes import MemoryUnitOfWork

    store, facility, _moment = _domain_world()
    spot = store.spots.get("spot-memory-0")
    floor, zone = spot.floor, spot.zone
    with pytest.raises(RuntimeError, match="abort"):
        with MemoryUnitOfWork(store) as unit:
            floor.name = "Changed related object"
            zone.accent = "red"
            spot.maintenance_reason = "temporary"
            spot.floor = None
            spot.transient_note = "must disappear"
            del facility.snapshot_label
            raise RuntimeError("abort")
    assert unit.rolled_back
    assert spot.floor is floor
    assert spot.zone is zone
    assert floor.name == "Memory deck"
    assert zone.accent == "blue"
    assert spot.maintenance_reason is None
    assert facility.snapshot_label == "memory"
    assert not hasattr(spot, "transient_note")
    assert floor.facility is facility
    assert facility.floors[0] is floor


def test_memory_rollback_restores_deleted_and_replaced_objects() -> None:
    from domain.entities import Vehicle
    from tests.service_fakes import MemoryUnitOfWork, add_settings

    store, facility, _moment = _domain_world()
    original_spot = store.spots.get("spot-memory-0")
    original_settings = facility.settings
    with MemoryUnitOfWork(store) as unit:
        del store.spots.by_id[original_spot.id]
        store.facilities.by_id[facility.id] = Vehicle(id=facility.id, plate_number="REPLACEMENT")
        del store.settings.by_id[original_settings.id]
        store._settings_by_facility.clear()
        original_spot.code = "CHANGED"
        store.vehicles.add(Vehicle(id="new-vehicle", plate_number="NEW-100"))
        unit.rollback()
    assert store.spots.get(original_spot.id) is original_spot
    assert original_spot.code == "P-M0"
    assert store.facilities.get(facility.id) is facility
    assert store.settings.get(original_settings.id) is original_settings
    assert unit.repositories.settings.get_for_facility(facility.id) is original_settings
    assert store.vehicles.values() == []
    # A mark is reusable: restoring once must not mutate its saved containers.
    with MemoryUnitOfWork(store) as unit:
        add_settings(store, original_settings)
        facility.floors.clear()
        unit.rollback()
        facility.floors.clear()
        unit.rollback()
    assert len(facility.floors) == 1


def test_memory_rollback_restores_relationship_collections_and_shared_identity() -> None:
    from domain.entities import Vehicle
    from tests.service_fakes import MemoryUnitOfWork

    store, facility, _moment = _domain_world()
    floor = facility.floors[0]
    zone = floor.zones[0]
    first, second = floor.spots
    with MemoryUnitOfWork(store) as unit:
        floor.spots.pop(0)
        zone.spots.append(Vehicle(id="transient", plate_number="TEMP-100"))
        facility.floors.append(floor)
        zone.floor = None
        unit.rollback()
    assert len(facility.floors) == 1
    assert len(floor.spots) == len(zone.spots) == 2
    assert floor.spots[0] is zone.spots[0] is first
    assert floor.spots[1] is zone.spots[1] is second
    assert zone.floor is floor
    assert first.floor is second.floor is floor
    assert first.zone is second.zone is zone
