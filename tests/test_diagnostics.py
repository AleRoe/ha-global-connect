"""Tests for privacy-safe diagnostics."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

from homeassistant.const import CONF_HOST
from pytest_homeassistant.common import MockConfigEntry

from custom_components.global_connect.const import CONF_MAC, DOMAIN
from custom_components.global_connect.diagnostics import async_get_config_entry_diagnostics
from custom_components.global_connect.models import (
    Capability,
    IrMode,
    ModuleType,
    SerialConfiguration,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def test_diagnostics_include_runtime_but_not_network_identity(
    hass: HomeAssistant,
) -> None:
    """Expose troubleshooting state while redacting host and MAC values."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Serial module",
        data={CONF_HOST: "192.0.2.10", CONF_MAC: "001122334455"},
    )
    entry.runtime_data = SimpleNamespace(
        available=True,
        firmware="710-4003-05",
        capability=Capability(1, 1, ModuleType.SERIAL),
        ir_modes={1: IrMode.EMITTER},
        states={1: 0},
        serial_configuration=SerialConfiguration(
            9_600,
            "FLOW_NONE",
            "PARITY_NO",
            "STOPBITS_1",
        ),
    )

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    serialized = str(diagnostics)
    assert "192.0.2.10" not in serialized
    assert "001122334455" not in serialized
    assert diagnostics["capability"]["type"] == "SERIAL"
    assert diagnostics["serial_configuration"]["baudrate"] == 9_600


async def test_diagnostics_handle_uninitialized_optional_data(hass: HomeAssistant) -> None:
    """Represent unavailable optional capability data explicitly."""
    entry = MockConfigEntry(domain=DOMAIN, title="Module", data={CONF_HOST: "module.local"})
    entry.runtime_data = SimpleNamespace(
        available=False,
        firmware="unknown",
        capability=None,
        ir_modes={},
        states={},
        serial_configuration=None,
    )
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["capability"] is None
    assert diagnostics["serial_configuration"] is None
