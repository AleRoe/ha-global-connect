"""Constants for the Global Connect integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "global_connect"
DEFAULT_PORT = 4998
DEFAULT_TIMEOUT = 5.0
DEFAULT_RECONNECT_DELAY = 1.0
MAX_RECONNECT_DELAY = 60.0

CONF_MAC = "mac"

PLATFORMS = (
    Platform.BINARY_SENSOR,
    Platform.INFRARED,
    Platform.SWITCH,
)

