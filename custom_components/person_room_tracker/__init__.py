"""Person Room Tracker custom integration for Home Assistant."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN, LOGGER, PLATFORMS
from .coordinator import PersonRoomRuntime


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Person Room Tracker from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    # Options override data when present
    data = {**entry.data, **entry.options}
    runtime = PersonRoomRuntime(hass, data)
    await runtime.async_start()

    hass.data[DOMAIN][entry.entry_id] = runtime

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    LOGGER.info("Person Room Tracker set up for %s", entry.title)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    runtime: PersonRoomRuntime = hass.data[DOMAIN][entry.entry_id]
    runtime.async_stop()

    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
    return unloaded


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
