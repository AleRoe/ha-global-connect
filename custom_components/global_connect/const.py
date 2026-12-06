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
SERIAL_FLOW_CONTROL_NONE = "none"
SERIAL_FLOW_CONTROL_HARDWARE = "hardware"
SERIAL_PARITY_NONE = "none"
SERIAL_PARITY_ODD = "odd"
SERIAL_PARITY_EVEN = "even"
SERIAL_STOP_BITS_ONE = "one"
SERIAL_STOP_BITS_TWO = "two"

PLATFORMS = (
    Platform.BINARY_SENSOR,
    Platform.INFRARED,
    Platform.SWITCH,
)
