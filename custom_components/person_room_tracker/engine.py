"""Presence inference engine for a single person from room occupancy sensors."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class RoomConfig:
    """One room and its occupancy binary sensors."""

    name: str
    occupancy_entities: tuple[str, ...]


@dataclass
class OccupancySample:
    """Latest known state of one occupancy entity."""

    state: str
    last_on: datetime | None = None


@dataclass(frozen=True)
class InferenceResult:
    """Result of a presence inference pass."""

    room: str
    confidence: str
    active_rooms: tuple[str, ...] = ()
    source_entity: str | None = None
    since: datetime | None = None


@dataclass
class PresenceEngine:
    """Infer a single person's room from occupancy sensors.

    Rules (v1):
    1. Person away -> away
    2. Exactly one active room -> that room
    3. Multiple active rooms -> room with most recent last_on
    4. No active rooms -> hold last room for holdover_seconds, then unknown
    """

    rooms: tuple[RoomConfig, ...]
    holdover_seconds: int = 120
    away_states: tuple[str, ...] = ("not_home", "away", "unknown", "unavailable")
    _last_room: str | None = field(default=None, init=False, repr=False)
    _last_room_cleared_at: datetime | None = field(
        default=None, init=False, repr=False
    )
    _last_result: InferenceResult | None = field(default=None, init=False, repr=False)

    def infer(
        self,
        *,
        person_state: str | None,
        occupancy: dict[str, OccupancySample],
        now: datetime | None = None,
    ) -> InferenceResult:
        """Compute current room from person + occupancy samples."""
        now = now or _utcnow()

        if person_state is not None and person_state in self.away_states:
            result = InferenceResult(
                room="away",
                confidence="away",
                active_rooms=(),
                source_entity=None,
                since=now,
            )
            self._last_room = None
            self._last_room_cleared_at = None
            self._last_result = result
            return result

        active: list[tuple[str, datetime | None, str | None]] = []
        for room in self.rooms:
            room_on = False
            best_on: datetime | None = None
            best_entity: str | None = None
            for entity_id in room.occupancy_entities:
                sample = occupancy.get(entity_id)
                if sample is None:
                    continue
                if sample.state == "on":
                    room_on = True
                    if sample.last_on is not None and (
                        best_on is None or sample.last_on > best_on
                    ):
                        best_on = sample.last_on
                        best_entity = entity_id
            if room_on:
                active.append((room.name, best_on, best_entity))

        active_names = tuple(item[0] for item in active)

        if len(active) == 1:
            room_name, last_on, source = active[0]
            self._last_room = room_name
            self._last_room_cleared_at = None
            result = InferenceResult(
                room=room_name,
                confidence="single",
                active_rooms=active_names,
                source_entity=source,
                since=last_on or now,
            )
            self._last_result = result
            return result

        if len(active) > 1:
            # Prefer most recently turned-on occupancy entity.
            def sort_key(item: tuple[str, datetime | None, str | None]) -> datetime:
                return item[1] or datetime.min.replace(tzinfo=timezone.utc)

            room_name, last_on, source = max(active, key=sort_key)
            self._last_room = room_name
            self._last_room_cleared_at = None
            result = InferenceResult(
                room=room_name,
                confidence="multi",
                active_rooms=active_names,
                source_entity=source,
                since=last_on or now,
            )
            self._last_result = result
            return result

        # No active rooms
        if self._last_room is not None:
            if self._last_room_cleared_at is None:
                self._last_room_cleared_at = now
            elapsed = now - self._last_room_cleared_at
            if elapsed <= timedelta(seconds=self.holdover_seconds):
                result = InferenceResult(
                    room=self._last_room,
                    confidence="holdover",
                    active_rooms=(),
                    source_entity=None,
                    since=self._last_room_cleared_at,
                )
                self._last_result = result
                return result

        self._last_room = None
        self._last_room_cleared_at = None
        result = InferenceResult(
            room="unknown",
            confidence="unknown",
            active_rooms=(),
            source_entity=None,
            since=now,
        )
        self._last_result = result
        return result

    @property
    def last_result(self) -> InferenceResult | None:
        """Return the last inference result, if any."""
        return self._last_result
