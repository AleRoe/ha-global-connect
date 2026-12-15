"""Expose GC232 bridges through Home Assistant serial discovery."""

from __future__ import annotations

from homeassistant.components.usb import (
    SerialDevice,
    async_notify_serial_ports_changed,
    async_register_serial_port_scanner,
)
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback

from .const import CONF_MAC, DOMAIN, SERIAL_BRIDGE_PORT
from .models import ModuleType
from .serial_port import build_serial_bridge_url


@callback
def _async_scan_serial_ports(hass: HomeAssistant) -> list[SerialDevice]:
    """Return serial bridge ports from loaded Global Connect entries."""
    ports: list[SerialDevice] = []
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        runtime = entry.runtime_data
        if runtime.module_type is not ModuleType.SERIAL:
            continue
        url = build_serial_bridge_url(entry.data[CONF_HOST], SERIAL_BRIDGE_PORT)
        ports.append(
            SerialDevice(
                device=url,
                resolved_device=url,
                serial_number=entry.data.get(CONF_MAC),
                manufacturer="Global Caché",
                description="Global Connect RS-232 serial port",
                interface_description="RS-232",
            ),
        )
    return ports


@callback
def async_setup_serial_discovery(hass: HomeAssistant) -> None:
    """Register the Global Connect serial port provider."""
    async_register_serial_port_scanner(hass, _async_scan_serial_ports)


__all__ = ["async_notify_serial_ports_changed", "async_setup_serial_discovery"]
