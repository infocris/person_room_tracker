"""Runtime coordinator that listens to HA state changes and runs PresenceEngine."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event, async_call_later

from .const import (
    CONF_AWAY_STATES,
    CONF_HOLDOVER_SECONDS,
    CONF_OCCUPANCY_ENTITIES,
    CONF_PERSON_ENTITY,
    CONF_ROOM_NAME,
    CONF_ROOMS,
    DEFAULT_AWAY_STATES,
    DEFAULT_HOLDOVER_SECONDS,
    LOGGER,
)
from .engine import InferenceResult, OccupancySample, PresenceEngine, RoomConfig


class PersonRoomRuntime:
    """Event-driven bridge between Home Assistant states and PresenceEngine."""

    def __init__(self, hass: HomeAssistant, data: dict[str, Any]) -> None:
        self.hass = hass
        self._data = data
        self._listeners: list[Callable[[InferenceResult], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._holdover_unsub: CALLBACK_TYPE | None = None
        self.engine = self._build_engine(data)
        self.result: InferenceResult | None = None

    @staticmethod
    def _build_engine(data: dict[str, Any]) -> PresenceEngine:
        rooms = tuple(
            RoomConfig(
                name=room[CONF_ROOM_NAME],
                occupancy_entities=tuple(room[CONF_OCCUPANCY_ENTITIES]),
            )
            for room in data.get(CONF_ROOMS, [])
        )
        away_states = tuple(data.get(CONF_AWAY_STATES, DEFAULT_AWAY_STATES))
        holdover = int(data.get(CONF_HOLDOVER_SECONDS, DEFAULT_HOLDOVER_SECONDS))
        return PresenceEngine(
            rooms=rooms,
            holdover_seconds=holdover,
            away_states=away_states,
        )

    @property
    def person_entity(self) -> str | None:
        """Optional person / device_tracker entity for home/away."""
        value = self._data.get(CONF_PERSON_ENTITY)
        return value or None

    @property
    def watched_entities(self) -> set[str]:
        """All entity IDs that should trigger a recompute."""
        entities: set[str] = set()
        if self.person_entity:
            entities.add(self.person_entity)
        for room in self.engine.rooms:
            entities.update(room.occupancy_entities)
        return entities

    def async_add_listener(
        self, listener: Callable[[InferenceResult], None]
    ) -> CALLBACK_TYPE:
        """Register a callback invoked after each inference."""
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            self._listeners.remove(listener)

        return remove

    async def async_start(self) -> None:
        """Subscribe to state changes and compute initial state."""
        entities = list(self.watched_entities)
        if entities:
            self._unsubs.append(
                async_track_state_change_event(
                    self.hass, entities, self._async_state_changed
                )
            )
        self._recompute()

    @callback
    def async_stop(self) -> None:
        """Unsubscribe all listeners."""
        if self._holdover_unsub:
            self._holdover_unsub()
            self._holdover_unsub = None
        while self._unsubs:
            self._unsubs.pop()()

    @callback
    def _async_state_changed(self, event: Event[EventStateChangedData]) -> None:
        """Handle a watched entity state change."""
        new_state = event.data.get("new_state")
        entity_id = event.data.get("entity_id")
        # Refresh last_on for occupancy entities when they turn on
        if (
            new_state is not None
            and new_state.state == "on"
            and entity_id
            and entity_id != self.person_entity
        ):
            # Engine reads last_on from OccupancySample built in _recompute
            pass
        self._recompute()

    def _collect_occupancy(self) -> dict[str, OccupancySample]:
        occupancy: dict[str, OccupancySample] = {}
        for room in self.engine.rooms:
            for entity_id in room.occupancy_entities:
                state = self.hass.states.get(entity_id)
                if state is None:
                    occupancy[entity_id] = OccupancySample(state="unavailable")
                    continue
                last_on: datetime | None = None
                if state.state == "on":
                    last_changed = state.last_changed
                    if last_changed.tzinfo is None:
                        last_changed = last_changed.replace(tzinfo=timezone.utc)
                    last_on = last_changed
                occupancy[entity_id] = OccupancySample(
                    state=state.state, last_on=last_on
                )
        return occupancy

    def _recompute(self) -> None:
        person_state: str | None = None
        if self.person_entity:
            state = self.hass.states.get(self.person_entity)
            person_state = state.state if state else "unavailable"

        result = self.engine.infer(
            person_state=person_state,
            occupancy=self._collect_occupancy(),
        )
        self.result = result
        LOGGER.debug(
            "Inference: room=%s confidence=%s active=%s source=%s",
            result.room,
            result.confidence,
            result.active_rooms,
            result.source_entity,
        )

        self._schedule_holdover_if_needed(result)

        for listener in list(self._listeners):
            listener(result)

    def _schedule_holdover_if_needed(self, result: InferenceResult) -> None:
        """When in holdover, schedule a recompute when holdover expires."""
        if self._holdover_unsub:
            self._holdover_unsub()
            self._holdover_unsub = None

        if result.confidence != "holdover":
            return

        holdover = self.engine.holdover_seconds

        @callback
        def _expire(_now: datetime) -> None:
            self._holdover_unsub = None
            self._recompute()

        self._holdover_unsub = async_call_later(self.hass, holdover, _expire)
