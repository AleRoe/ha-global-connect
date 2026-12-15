"""Tests for Global Connect entities."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant.common import MockConfigEntry

from custom_components.global_connect.binary_sensor import GlobalConnectBinarySensor
from custom_components.global_connect.const import CONF_MAC, DOMAIN
from custom_components.global_connect.entity import GlobalConnectEntity
from custom_components.global_connect.infrared import GlobalConnectInfraredEmitter
from custom_components.global_connect.models import IrMode
from custom_components.global_connect.switch import GlobalConnectRelay


def _entry() -> MockConfigEntry:
    """Return a loaded test entry."""
    runtime = SimpleNamespace(
        available=True,
        model="Global Connect IR (3-port)",
        firmware="710-4003-05",
        states={1: 1},
        client=SimpleNamespace(
            async_send_ir=AsyncMock(), async_set_state=AsyncMock(return_value=1)
        ),
        update_state=MagicMock(),
        async_refresh_state=AsyncMock(),
        add_listener=MagicMock(return_value=MagicMock()),
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Global Connect IR (test)",
        unique_id="001122334455",
        data={CONF_HOST: "192.0.2.10", CONF_PORT: 4998, CONF_MAC: "001122334455"},
    )
    entry.runtime_data = runtime
    return entry


def test_base_entity_device_info_and_translated_names() -> None:
    """Expose device metadata and translation-backed entity names."""
    entry = _entry()
    entity = GlobalConnectEntity(entry)
    info = entity.device_info
    assert info["manufacturer"] == "Global Caché"
    assert info["configuration_url"] == "http://192.0.2.10"
    assert info["connections"] == {("mac", "001122334455")}
    assert entity.available

    sensor = GlobalConnectBinarySensor(entry, 1, IrMode.SENSOR)
    relay = GlobalConnectRelay(entry, 2)
    emitter = GlobalConnectInfraredEmitter(entry, 3)
    assert (sensor.translation_key, sensor.translation_placeholders) == (
        "sensor_input",
        {"number": "1"},
    )
    assert (relay.translation_key, relay.translation_placeholders) == (
        "relay",
        {"number": "2"},
    )
    assert (emitter.translation_key, emitter.translation_placeholders) == (
        "ir_output",
        {"number": "3"},
    )


async def test_sensor_poll_and_relay_commands() -> None:
    """Poll only sensor-mode inputs and route relay commands through the runtime."""
    entry = _entry()
    sensor = GlobalConnectBinarySensor(entry, 1, IrMode.SENSOR)
    assert sensor.is_on
    await sensor.async_update()
    entry.runtime_data.async_refresh_state.assert_awaited_once_with(1)

    relay = GlobalConnectRelay(entry, 1)
    await relay.async_turn_on()
    entry.runtime_data.client.async_set_state.assert_awaited_once_with(1, 1, 1)
    entry.runtime_data.update_state.assert_called_once_with(1, 1)


async def test_infrared_errors_are_translation_backed() -> None:
    """Raise stable translated errors for invalid and failed IR commands."""
    entry = _entry()
    emitter = GlobalConnectInfraredEmitter(entry, 1)
    command = SimpleNamespace(modulation=None, get_raw_timings=MagicMock(return_value=[]))
    with pytest.raises(HomeAssistantError) as error:
        await emitter.async_send_command(command)
    assert error.value.translation_key == "frequency_required"

    command.modulation = 38_000
    command.get_raw_timings.return_value = [500, -500]
    entry.runtime_data.client.async_send_ir.side_effect = ValueError("bad timings")
    with pytest.raises(HomeAssistantError) as error:
        await emitter.async_send_command(command)
    assert error.value.translation_key == "transmission_failed"
    assert error.value.translation_placeholders == {"error": "bad timings"}


def test_entity_without_discovery_mac_uses_entry_identity() -> None:
    """Keep manually configured devices stable without inventing a MAC connection."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "module.local", CONF_PORT: 4998},
    )
    entry.runtime_data = _entry().runtime_data
    info = GlobalConnectEntity(entry).device_info
    assert info["identifiers"] == {(DOMAIN, entry.entry_id)}
    assert not info["connections"]
