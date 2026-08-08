"""Constants for person_room_tracker."""
from logging import Logger, getLogger

from homeassistant.const import Platform

LOGGER: Logger = getLogger(__package__)

DOMAIN = "person_room_tracker"
NAME = "Person Room Tracker"
VERSION = "1.0.0"

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.DEVICE_TRACKER]

CONF_PERSON_ENTITY = "person_entity"
CONF_ROOMS = "rooms"
CONF_ROOM_NAME = "room_name"
CONF_OCCUPANCY_ENTITIES = "occupancy_entities"
CONF_HOLDOVER_SECONDS = "holdover_seconds"
CONF_AWAY_STATES = "away_states"

DEFAULT_HOLDOVER_SECONDS = 120
DEFAULT_AWAY_STATES = ["not_home", "away", "unknown", "unavailable"]

STATE_AWAY = "away"
STATE_UNKNOWN = "unknown"

ATTR_CONFIDENCE = "confidence"
ATTR_ACTIVE_ROOMS = "active_rooms"
ATTR_SOURCE_ENTITY = "source_entity"
ATTR_SINCE = "since"
ATTR_ROOM = "room"

CONFIDENCE_AWAY = "away"
CONFIDENCE_SINGLE = "single"
CONFIDENCE_MULTI = "multi"
CONFIDENCE_HOLDOVER = "holdover"
CONFIDENCE_UNKNOWN = "unknown"
