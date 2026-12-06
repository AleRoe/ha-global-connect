"""Diagnostics for Global Connect."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .entity import GlobalConnectConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: GlobalConnectConfigEntry,
) -> dict[str, Any]:
    """Return non-sensitive diagnostics."""
    del hass
    runtime = entry.runtime_data
    capability = runtime.capability
    serial = runtime.serial_configuration
    return {
        "entry": {
            "title": entry.title,
        },
        "connection": {
            "connected": runtime.available,
        },
        "firmware": runtime.firmware,
        "capability": None
        if capability is None
        else {
            "module": capability.module,
            "ports": capability.ports,
            "type": capability.module_type.value,
            "subtype": capability.subtype,
        },
        "ir_modes": {str(port): mode.value for port, mode in runtime.ir_modes.items()},
        "states": {str(port): state for port, state in runtime.states.items()},
        "serial_configuration": None
        if serial is None
        else {
            "baudrate": serial.baudrate,
            "flow_control": serial.flow_control,
            "parity": serial.parity,
            "stop_bits": serial.stop_bits,
        },
    }

