"""Sensor platform for Person Room Tracker."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    ATTR_ACTIVE_ROOMS,
    ATTR_CONFIDENCE,
    ATTR_SINCE,
    ATTR_SOURCE_ENTITY,
    DOMAIN,
    NAME,
    VERSION,
)
from .coordinator import PersonRoomRuntime
from .engine import InferenceResult


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the room sensor from a config entry."""
    runtime: PersonRoomRuntime = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([PersonRoomSensor(runtime, entry)])


class PersonRoomSensor(SensorEntity):
    """Sensor exposing the inferred current room."""

    _attr_has_entity_name = True
    _attr_name = "Room"
    _attr_icon = "mdi:floor-plan"
    _attr_should_poll = False

    def __init__(self, runtime: PersonRoomRuntime, entry: ConfigEntry) -> None:
        self._runtime = runtime
        self._entry = entry
        title = entry.data.get(CONF_NAME, entry.title)
        self._attr_unique_id = f"{entry.entry_id}_room"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=title,
            manufacturer=NAME,
            model="Room inference",
            sw_version=VERSION,
        )
        self._apply_result(runtime.result)

    async def async_added_to_hass(self) -> None:
        """Register runtime listener."""
        self.async_on_remove(self._runtime.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self, result: InferenceResult) -> None:
        self._apply_result(result)
        self.async_write_ha_state()

    def _apply_result(self, result: InferenceResult | None) -> None:
        if result is None:
            self._attr_native_value = "unknown"
            self._attr_extra_state_attributes = {
                ATTR_CONFIDENCE: "unknown",
                ATTR_ACTIVE_ROOMS: [],
                ATTR_SOURCE_ENTITY: None,
                ATTR_SINCE: None,
            }
            return
        self._attr_native_value = result.room
        self._attr_extra_state_attributes = {
            ATTR_CONFIDENCE: result.confidence,
            ATTR_ACTIVE_ROOMS: list(result.active_rooms),
            ATTR_SOURCE_ENTITY: result.source_entity,
            ATTR_SINCE: result.since.isoformat() if result.since else None,
        }
