"""Unit tests for PresenceEngine (no Home Assistant required)."""
from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ENGINE_PATH = ROOT / "custom_components" / "person_room_tracker" / "engine.py"

_spec = importlib.util.spec_from_file_location("person_room_tracker_engine", ENGINE_PATH)
assert _spec and _spec.loader
engine = importlib.util.module_from_spec(_spec)
sys.modules["person_room_tracker_engine"] = engine
_spec.loader.exec_module(engine)

PresenceEngine = engine.PresenceEngine
RoomConfig = engine.RoomConfig
OccupancySample = engine.OccupancySample


def _ts(minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 8, 3, 12, minute, second, tzinfo=timezone.utc)


@pytest.fixture
def rooms() -> tuple[RoomConfig, ...]:
    return (
        RoomConfig("salon", ("binary_sensor.salon",)),
        RoomConfig("chambre", ("binary_sensor.chambre",)),
        RoomConfig("cuisine", ("binary_sensor.cuisine_a", "binary_sensor.cuisine_b")),
    )


@pytest.fixture
def engine_obj(rooms: tuple[RoomConfig, ...]) -> PresenceEngine:
    return PresenceEngine(rooms=rooms, holdover_seconds=120)


def test_away_ignores_occupancy(engine_obj: PresenceEngine) -> None:
    result = engine_obj.infer(
        person_state="not_home",
        occupancy={
            "binary_sensor.salon": OccupancySample("on", _ts()),
        },
        now=_ts(),
    )
    assert result.room == "away"
    assert result.confidence == "away"
    assert result.active_rooms == ()


def test_single_active_room(engine_obj: PresenceEngine) -> None:
    result = engine_obj.infer(
        person_state="home",
        occupancy={
            "binary_sensor.salon": OccupancySample("on", _ts(1)),
            "binary_sensor.chambre": OccupancySample("off"),
            "binary_sensor.cuisine_a": OccupancySample("off"),
            "binary_sensor.cuisine_b": OccupancySample("off"),
        },
        now=_ts(2),
    )
    assert result.room == "salon"
    assert result.confidence == "single"
    assert result.active_rooms == ("salon",)
    assert result.source_entity == "binary_sensor.salon"


def test_multi_prefers_most_recent(engine_obj: PresenceEngine) -> None:
    result = engine_obj.infer(
        person_state="home",
        occupancy={
            "binary_sensor.salon": OccupancySample("on", _ts(1)),
            "binary_sensor.chambre": OccupancySample("on", _ts(3)),
            "binary_sensor.cuisine_a": OccupancySample("off"),
            "binary_sensor.cuisine_b": OccupancySample("off"),
        },
        now=_ts(4),
    )
    assert result.room == "chambre"
    assert result.confidence == "multi"
    assert set(result.active_rooms) == {"salon", "chambre"}


def test_cuisine_any_sensor_activates_room(engine_obj: PresenceEngine) -> None:
    result = engine_obj.infer(
        person_state="home",
        occupancy={
            "binary_sensor.salon": OccupancySample("off"),
            "binary_sensor.chambre": OccupancySample("off"),
            "binary_sensor.cuisine_a": OccupancySample("off"),
            "binary_sensor.cuisine_b": OccupancySample("on", _ts(5)),
        },
        now=_ts(5),
    )
    assert result.room == "cuisine"
    assert result.confidence == "single"
    assert result.source_entity == "binary_sensor.cuisine_b"


def test_holdover_keeps_last_room(engine_obj: PresenceEngine) -> None:
    engine_obj.infer(
        person_state="home",
        occupancy={
            "binary_sensor.salon": OccupancySample("on", _ts(1)),
            "binary_sensor.chambre": OccupancySample("off"),
            "binary_sensor.cuisine_a": OccupancySample("off"),
            "binary_sensor.cuisine_b": OccupancySample("off"),
        },
        now=_ts(1),
    )
    cleared = {
        "binary_sensor.salon": OccupancySample("off"),
        "binary_sensor.chambre": OccupancySample("off"),
        "binary_sensor.cuisine_a": OccupancySample("off"),
        "binary_sensor.cuisine_b": OccupancySample("off"),
    }
    hold = engine_obj.infer(person_state="home", occupancy=cleared, now=_ts(2))
    assert hold.room == "salon"
    assert hold.confidence == "holdover"

    still = engine_obj.infer(
        person_state="home",
        occupancy=cleared,
        now=_ts(1) + timedelta(seconds=100),
    )
    assert still.room == "salon"
    assert still.confidence == "holdover"


def test_holdover_expires_to_unknown(engine_obj: PresenceEngine) -> None:
    engine_obj.infer(
        person_state="home",
        occupancy={
            "binary_sensor.salon": OccupancySample("on", _ts(0)),
            "binary_sensor.chambre": OccupancySample("off"),
            "binary_sensor.cuisine_a": OccupancySample("off"),
            "binary_sensor.cuisine_b": OccupancySample("off"),
        },
        now=_ts(0),
    )
    cleared = {
        "binary_sensor.salon": OccupancySample("off"),
        "binary_sensor.chambre": OccupancySample("off"),
        "binary_sensor.cuisine_a": OccupancySample("off"),
        "binary_sensor.cuisine_b": OccupancySample("off"),
    }
    t_clear = _ts(1)
    engine_obj.infer(person_state="home", occupancy=cleared, now=t_clear)
    expired = engine_obj.infer(
        person_state="home",
        occupancy=cleared,
        now=t_clear + timedelta(seconds=121),
    )
    assert expired.room == "unknown"
    assert expired.confidence == "unknown"


def test_no_person_entity_still_tracks(engine_obj: PresenceEngine) -> None:
    result = engine_obj.infer(
        person_state=None,
        occupancy={
            "binary_sensor.chambre": OccupancySample("on", _ts(2)),
            "binary_sensor.salon": OccupancySample("off"),
            "binary_sensor.cuisine_a": OccupancySample("off"),
            "binary_sensor.cuisine_b": OccupancySample("off"),
        },
        now=_ts(2),
    )
    assert result.room == "chambre"
    assert result.confidence == "single"


def test_away_resets_holdover(engine_obj: PresenceEngine) -> None:
    engine_obj.infer(
        person_state="home",
        occupancy={
            "binary_sensor.salon": OccupancySample("on", _ts(0)),
            "binary_sensor.chambre": OccupancySample("off"),
            "binary_sensor.cuisine_a": OccupancySample("off"),
            "binary_sensor.cuisine_b": OccupancySample("off"),
        },
        now=_ts(0),
    )
    engine_obj.infer(person_state="not_home", occupancy={}, now=_ts(1))
    result = engine_obj.infer(
        person_state="home",
        occupancy={
            "binary_sensor.salon": OccupancySample("off"),
            "binary_sensor.chambre": OccupancySample("off"),
            "binary_sensor.cuisine_a": OccupancySample("off"),
            "binary_sensor.cuisine_b": OccupancySample("off"),
        },
        now=_ts(2),
    )
    assert result.room == "unknown"
