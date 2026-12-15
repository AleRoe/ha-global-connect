"""Tests for the per-entry Global Connect runtime."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.global_connect.models import (
    Capability,
    IrMode,
    ModuleType,
    SerialConfiguration,
)
from custom_components.global_connect.runtime import GlobalConnectRuntime


def _client(capability: Capability) -> MagicMock:
    """Return a client mock that can initialize a runtime."""
    client = MagicMock()
    client.connected = True
    client.async_connect = AsyncMock()
    client.async_get_version = AsyncMock(return_value="710-4003-05")
    client.async_get_devices = AsyncMock(return_value=[capability])
    client.async_close = AsyncMock()
    client.async_add_availability_callback.return_value = MagicMock()
    return client


async def test_relay_runtime_tracks_state_and_availability(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Initialize relay subscriptions and announce availability transitions once."""
    client = _client(Capability(1, 2, ModuleType.RELAY))
    unsubscribe = MagicMock()
    callbacks = {}

    async def subscribe(_module: int, port: int, callback: object) -> object:
        callbacks[port] = callback
        return unsubscribe

    client.async_subscribe_state = AsyncMock(side_effect=subscribe)
    runtime = GlobalConnectRuntime(client)
    listener = MagicMock()
    remove_listener = runtime.add_listener(listener)

    await runtime.async_initialize()
    assert runtime.firmware == "710-4003-05"
    assert runtime.model == "Global Connect Relay (2-port)"
    assert callbacks.keys() == {1, 2}

    callbacks[1](1)
    assert runtime.states == {1: 1}
    listener.assert_called_once()

    availability_callback = client.async_add_availability_callback.call_args.args[0]
    with caplog.at_level(logging.INFO):
        availability_callback(False)
        availability_callback(False)
        availability_callback(True)
    assert caplog.messages.count("The Global Connect module is unavailable") == 1
    assert caplog.messages.count("The Global Connect module is available again") == 1

    remove_listener()
    await runtime.async_shutdown()
    assert unsubscribe.call_count == 2
    client.async_close.assert_awaited_once()


async def test_ir_runtime_initializes_polled_and_notified_sensors() -> None:
    """Read IR modes and initialize each sensor mode through its supported path."""
    client = _client(Capability(1, 3, ModuleType.IR, "OUT"))
    client.async_get_ir_mode = AsyncMock(
        side_effect=[IrMode.SENSOR, IrMode.SENSOR_NOTIFY, IrMode.EMITTER],
    )
    client.async_get_state = AsyncMock(return_value=1)
    client.async_subscribe_state = AsyncMock(return_value=MagicMock())
    runtime = GlobalConnectRuntime(client)

    await runtime.async_initialize()

    assert runtime.ir_modes == {
        1: IrMode.SENSOR,
        2: IrMode.SENSOR_NOTIFY,
        3: IrMode.EMITTER,
    }
    assert runtime.states == {1: 1}
    client.async_subscribe_state.assert_awaited_once()

    client.async_get_state.return_value = 0
    await runtime.async_refresh_state(1)
    assert runtime.states[1] == 0


async def test_serial_runtime_updates_configuration() -> None:
    """Load, change, and cache serial configuration."""
    original = SerialConfiguration(9_600, "FLOW_NONE", "PARITY_NO", "STOPBITS_1")
    updated = SerialConfiguration(19_200, "FLOW_HARDWARE", "PARITY_EVEN", "STOPBITS_2")
    client = _client(Capability(1, 1, ModuleType.SERIAL))
    client.async_get_serial_configuration = AsyncMock(return_value=original)
    client.async_set_serial_configuration = AsyncMock(return_value=updated)
    runtime = GlobalConnectRuntime(client)

    await runtime.async_initialize()
    assert runtime.model == "Global Connect Serial"
    assert runtime.serial_configuration == original
    assert await runtime.async_set_serial_configuration(updated) == updated
    assert runtime.serial_configuration == updated


async def test_runtime_rejects_missing_module_and_nonserial_write() -> None:
    """Reject an endpoint without module one and serial settings on other hardware."""
    client = _client(Capability(0, 0, ModuleType.HOST))
    runtime = GlobalConnectRuntime(client)
    with pytest.raises(ValueError, match="no functional module"):
        await runtime.async_initialize()

    runtime.capability = Capability(1, 1, ModuleType.IR)
    with pytest.raises(ValueError, match="not a serial module"):
        await runtime.async_set_serial_configuration(
            SerialConfiguration(9_600, "FLOW_NONE", "PARITY_NO", "STOPBITS_1"),
        )
