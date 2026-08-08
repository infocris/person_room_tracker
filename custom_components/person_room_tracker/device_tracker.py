"""Device tracker platform for Person Room Tracker."""
from __future__ import annotations

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME, STATE_HOME, STATE_NOT_HOME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    ATTR_ACTIVE_ROOMS,
    ATTR_CONFIDENCE,
    ATTR_ROOM,
    ATTR_SINCE,
    ATTR_SOURCE_ENTITY,
    DOMAIN,
    NAME,
    STATE_AWAY,
    STATE_UNKNOWN,
    VERSION,
)
from .coordinator import PersonRoomRuntime
from .engine import InferenceResult


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the device tracker from a config entry."""
    runtime: PersonRoomRuntime = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([PersonRoomTrackerEntity(runtime, entry)])


class PersonRoomTrackerEntity(TrackerEntity):
    """Device tracker: home when in a room, not_home when away."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_icon = "mdi:account-map"
    _attr_should_poll = False
    _attr_source_type = SourceType.ROUTER

    def __init__(self, runtime: PersonRoomRuntime, entry: ConfigEntry) -> None:
        self._runtime = runtime
        self._entry = entry
        title = entry.data.get(CONF_NAME, entry.title)
        self._attr_unique_id = f"{entry.entry_id}_tracker"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=title,
            manufacturer=NAME,
            model="Room inference",
            sw_version=VERSION,
        )
        self._location_name: str | None = STATE_NOT_HOME
        self._room: str = STATE_UNKNOWN
        self._apply_result(runtime.result)

    async def async_added_to_hass(self) -> None:
        """Register runtime listener."""
        self.async_on_remove(self._runtime.async_add_listener(self._handle_update))

    @property
    def location_name(self) -> str | None:
        """Return home / not_home for Person integration compatibility."""
        return self._location_name

    @property
    def latitude(self) -> float | None:
        """No GPS coordinates."""
        return None

    @property
    def longitude(self) -> float | None:
        """No GPS coordinates."""
        return None

    @property
    def extra_state_attributes(self) -> dict:
        """Expose inferred room and confidence."""
        result = self._runtime.result
        if result is None:
            return {ATTR_ROOM: self._room}
        return {
            ATTR_ROOM: result.room,
            ATTR_CONFIDENCE: result.confidence,
            ATTR_ACTIVE_ROOMS: list(result.active_rooms),
            ATTR_SOURCE_ENTITY: result.source_entity,
            ATTR_SINCE: result.since.isoformat() if result.since else None,
        }

    @callback
    def _handle_update(self, result: InferenceResult) -> None:
        self._apply_result(result)
        self.async_write_ha_state()

    def _apply_result(self, result: InferenceResult | None) -> None:
        if result is None:
            self._location_name = STATE_NOT_HOME
            self._room = STATE_UNKNOWN
            return
        self._room = result.room
        if result.room == STATE_AWAY:
            self._location_name = STATE_NOT_HOME
        elif result.room == STATE_UNKNOWN:
            # Still considered home but location unknown
            self._location_name = STATE_HOME
        else:
            self._location_name = STATE_HOME
