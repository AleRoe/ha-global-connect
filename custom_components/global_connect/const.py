"""Constants for the Global Connect integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "global_connect"
DEFAULT_PORT = 4998
DEFAULT_TIMEOUT = 5.0
DEFAULT_RECONNECT_DELAY = 1.0
MAX_RECONNECT_DELAY = 60.0
SERIAL_BRIDGE_PORT = 4999

CONF_MAC = "mac"
CONF_SERIAL_BAUDRATE = "baudrate"
CONF_SERIAL_FLOW_CONTROL = "flow_control"
CONF_SERIAL_PARITY = "parity"
CONF_SERIAL_STOP_BITS = "stop_bits"
SERIAL_STOP_BITS_UNCHANGED = "unchanged"

PLATFORMS = (
    Platform.BINARY_SENSOR,
    Platform.INFRARED,
    Platform.SWITCH,
)
