"""Tests for Global Connect setup and unload."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.exceptions import ConfigEntryNotReady
from pytest_homeassistant.common import MockConfigEntry

from custom_components.global_connect import async_setup, async_setup_entry, async_unload_entry
from custom_components.global_connect.api import GlobalConnectConnectionError
from custom_components.global_connect.const import DOMAIN, PLATFORMS
from custom_components.global_connect.models import SerialConfiguration

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


def _entry() -> MockConfigEntry:
    """Return a config entry suitable for setup tests."""
    return MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.0.2.10", CONF_PORT: 4998},
    )


async def test_setup_registers_integration_serial_discovery(hass: HomeAssistant) -> None:
    """Register integration-wide serial discovery during component setup."""
    with patch(
        "custom_components.global_connect.serial_discovery.async_setup_serial_discovery",
    ) as setup_serial:
        assert await async_setup(hass, {})
    setup_serial.assert_called_once_with(hass)


async def test_setup_entry_initializes_forwards_and_notifies_serial(hass: HomeAssistant) -> None:
    """Initialize runtime, apply changed serial options, and load platforms."""
    entry = _entry()
    current = SerialConfiguration(9_600, "FLOW_NONE", "PARITY_NO", "STOPBITS_1")
    runtime = SimpleNamespace(
        serial_configuration=current,
        async_initialize=AsyncMock(),
        async_set_serial_configuration=AsyncMock(),
    )
    client = SimpleNamespace(async_close=AsyncMock())
    desired = SerialConfiguration(19_200, "FLOW_HARDWARE", "PARITY_EVEN", "STOPBITS_2")

    with (
        patch("custom_components.global_connect.GlobalConnectClient", return_value=client),
        patch("custom_components.global_connect.GlobalConnectRuntime", return_value=runtime),
        patch(
            "custom_components.global_connect.serial_configuration_from_options",
            return_value=(desired, True),
        ),
        patch.object(hass.config_entries, "async_forward_entry_setups", AsyncMock()) as forward,
        patch(
            "custom_components.global_connect.serial_discovery.async_notify_serial_ports_changed",
        ) as notify,
    ):
        await async_setup_entry(hass, entry)

    assert entry.runtime_data is runtime
    runtime.async_initialize.assert_awaited_once()
    runtime.async_set_serial_configuration.assert_awaited_once_with(desired)
    forward.assert_awaited_once_with(entry, PLATFORMS)
    notify.assert_called_once_with(hass)


async def test_setup_entry_closes_failed_client(hass: HomeAssistant) -> None:
    """Close the management session and request retry when setup fails."""
    entry = _entry()
    client = SimpleNamespace(async_close=AsyncMock())
    runtime = SimpleNamespace(
        async_initialize=AsyncMock(side_effect=GlobalConnectConnectionError("offline")),
    )
    with (
        patch("custom_components.global_connect.GlobalConnectClient", return_value=client),
        patch("custom_components.global_connect.GlobalConnectRuntime", return_value=runtime),
        pytest.raises(ConfigEntryNotReady) as error,
    ):
        await async_setup_entry(hass, entry)
    client.async_close.assert_awaited_once()
    assert error.value.translation_key == "cannot_connect"


async def test_unload_entry_stops_runtime_and_refreshes_serial_ports(
    hass: HomeAssistant,
) -> None:
    """Unload platforms before shutting down and withdrawing a serial port."""
    entry = _entry()
    runtime = SimpleNamespace(
        serial_configuration=MagicMock(),
        async_shutdown=AsyncMock(),
    )
    entry.runtime_data = runtime
    with (
        patch.object(
            hass.config_entries,
            "async_unload_platforms_or_raise",
            AsyncMock(),
        ) as unload,
        patch(
            "custom_components.global_connect.serial_discovery.async_notify_serial_ports_changed",
        ) as notify,
    ):
        await async_unload_entry(hass, entry)
    unload.assert_awaited_once_with(entry, PLATFORMS)
    runtime.async_shutdown.assert_awaited_once()
    notify.assert_called_once_with(hass)
