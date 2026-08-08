"""Config flow for Person Room Tracker."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

from .const import (
    CONF_HOLDOVER_SECONDS,
    CONF_OCCUPANCY_ENTITIES,
    CONF_PERSON_ENTITY,
    CONF_ROOM_NAME,
    CONF_ROOMS,
    DEFAULT_HOLDOVER_SECONDS,
    DOMAIN,
)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME): selector.TextSelector(),
        vol.Optional(CONF_PERSON_ENTITY): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["person", "device_tracker"]),
        ),
        vol.Required(
            CONF_HOLDOVER_SECONDS, default=DEFAULT_HOLDOVER_SECONDS
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=3600,
                mode=selector.NumberSelectorMode.BOX,
                unit_of_measurement="seconds",
            )
        ),
    }
)

STEP_ROOM_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ROOM_NAME): selector.TextSelector(),
        vol.Required(CONF_OCCUPANCY_ENTITIES): selector.EntitySelector(
            selector.EntitySelectorConfig(
                domain="binary_sensor",
                multiple=True,
            )
        ),
        vol.Optional("add_another", default=False): selector.BooleanSelector(),
    }
)


class PersonRoomTrackerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Person Room Tracker."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._name: str | None = None
        self._person_entity: str | None = None
        self._holdover_seconds: int = DEFAULT_HOLDOVER_SECONDS
        self._rooms: list[dict[str, Any]] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        if user_input is not None:
            self._name = user_input[CONF_NAME]
            self._person_entity = user_input.get(CONF_PERSON_ENTITY)
            self._holdover_seconds = int(user_input[CONF_HOLDOVER_SECONDS])
            await self.async_set_unique_id(
                f"{DOMAIN}_{self._name.lower().replace(' ', '_')}"
            )
            self._abort_if_unique_id_configured()
            return await self.async_step_room()

        return self.async_show_form(step_id="user", data_schema=STEP_USER_SCHEMA)

    async def async_step_room(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Collect one room mapping; loop until user stops adding."""
        errors: dict[str, str] = {}

        if user_input is not None:
            room_name = user_input[CONF_ROOM_NAME].strip()
            entities = user_input[CONF_OCCUPANCY_ENTITIES]
            if isinstance(entities, str):
                entities = [entities]
            if not room_name:
                errors["base"] = "invalid_room"
            elif not entities:
                errors["base"] = "no_sensors"
            else:
                self._rooms.append(
                    {
                        CONF_ROOM_NAME: room_name,
                        CONF_OCCUPANCY_ENTITIES: list(entities),
                    }
                )
                if user_input.get("add_another"):
                    return await self.async_step_room()
                return self._async_create_entry()

        return self.async_show_form(
            step_id="room",
            data_schema=STEP_ROOM_SCHEMA,
            errors=errors,
        )

    def _async_create_entry(self) -> FlowResult:
        data: dict[str, Any] = {
            CONF_NAME: self._name,
            CONF_HOLDOVER_SECONDS: self._holdover_seconds,
            CONF_ROOMS: self._rooms,
        }
        if self._person_entity:
            data[CONF_PERSON_ENTITY] = self._person_entity
        return self.async_create_entry(title=self._name or "Person", data=data)

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Create the options flow."""
        return PersonRoomTrackerOptionsFlow()


class PersonRoomTrackerOptionsFlow(config_entries.OptionsFlow):
    """Handle options for an existing entry (reconfigure rooms)."""

    def __init__(self) -> None:
        """Initialize options flow state (config_entry injected by HA)."""
        self._rooms: list[dict[str, Any]] | None = None
        self._person_entity: str | None = None
        self._holdover_seconds: int = DEFAULT_HOLDOVER_SECONDS
        self._initialized = False

    def _ensure_state(self) -> None:
        if self._initialized:
            return
        entry = self.config_entry
        self._rooms = list(
            entry.options.get(CONF_ROOMS, entry.data.get(CONF_ROOMS, []))
        )
        merged = {**entry.data, **entry.options}
        self._person_entity = merged.get(CONF_PERSON_ENTITY)
        self._holdover_seconds = int(
            merged.get(CONF_HOLDOVER_SECONDS, DEFAULT_HOLDOVER_SECONDS)
        )
        self._initialized = True

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage options: person + holdover, then rebuild rooms."""
        self._ensure_state()
        assert self._rooms is not None

        if user_input is not None:
            self._person_entity = user_input.get(CONF_PERSON_ENTITY)
            self._holdover_seconds = int(user_input[CONF_HOLDOVER_SECONDS])
            if user_input.get("rebuild_rooms"):
                self._rooms = []
                return await self.async_step_room()
            return self.async_create_entry(
                title="",
                data={
                    CONF_PERSON_ENTITY: self._person_entity,
                    CONF_HOLDOVER_SECONDS: self._holdover_seconds,
                    CONF_ROOMS: self._rooms,
                },
            )

        fields: dict[Any, Any] = {}
        person_field = vol.Optional(CONF_PERSON_ENTITY)
        if self._person_entity:
            person_field = vol.Optional(
                CONF_PERSON_ENTITY, default=self._person_entity
            )
        fields[person_field] = selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["person", "device_tracker"]),
        )
        fields[
            vol.Required(CONF_HOLDOVER_SECONDS, default=self._holdover_seconds)
        ] = selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=3600,
                mode=selector.NumberSelectorMode.BOX,
                unit_of_measurement="seconds",
            )
        )
        fields[vol.Optional("rebuild_rooms", default=False)] = (
            selector.BooleanSelector()
        )
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields))

    async def async_step_room(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Rebuild room list in options flow."""
        self._ensure_state()
        assert self._rooms is not None
        errors: dict[str, str] = {}

        if user_input is not None:
            room_name = user_input[CONF_ROOM_NAME].strip()
            entities = user_input[CONF_OCCUPANCY_ENTITIES]
            if isinstance(entities, str):
                entities = [entities]
            if not room_name or not entities:
                errors["base"] = "invalid_room"
            else:
                self._rooms.append(
                    {
                        CONF_ROOM_NAME: room_name,
                        CONF_OCCUPANCY_ENTITIES: list(entities),
                    }
                )
                if user_input.get("add_another"):
                    return await self.async_step_room()
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_PERSON_ENTITY: self._person_entity,
                        CONF_HOLDOVER_SECONDS: self._holdover_seconds,
                        CONF_ROOMS: self._rooms,
                    },
                )

        return self.async_show_form(
            step_id="room",
            data_schema=STEP_ROOM_SCHEMA,
            errors=errors,
        )
