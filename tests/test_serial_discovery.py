"""Tests for Home Assistant serial-port discovery."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import patch

from homeassistant.const import CONF_HOST
from pytest_homeassistant.common import MockConfigEntry

from custom_components.global_connect.const import CONF_MAC, DOMAIN
from custom_components.global_connect.models import ModuleType
from custom_components.global_connect.serial_discovery import (
    _async_scan_serial_ports,
    async_setup_serial_discovery,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


def test_scan_returns_only_loaded_serial_modules(hass: HomeAssistant) -> None:
    """Expose GC232 payload sockets and ignore other module types."""
    serial = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "gc232.local", CONF_MAC: "001122334455"},
    )
    serial.runtime_data = SimpleNamespace(module_type=ModuleType.SERIAL)
    infrared = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "gcir.local"})
    infrared.runtime_data = SimpleNamespace(module_type=ModuleType.IR)

    with patch.object(
        hass.config_entries,
        "async_loaded_entries",
        return_value=[serial, infrared],
    ):
        ports = _async_scan_serial_ports(hass)

    assert len(ports) == 1
    assert ports[0].device == "socket://gc232.local:4999"
    assert ports[0].serial_number == "001122334455"
    assert ports[0].manufacturer == "Global Caché"


def test_setup_registers_serial_scanner(hass: HomeAssistant) -> None:
    """Register the provider with Home Assistant's USB/serial subsystem."""
    with patch(
        "custom_components.global_connect.serial_discovery.async_register_serial_port_scanner",
    ) as register:
        async_setup_serial_discovery(hass)
    register.assert_called_once_with(hass, _async_scan_serial_ports)
