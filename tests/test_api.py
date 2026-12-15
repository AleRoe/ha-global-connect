"""Async tests for the serialized Unified TCP client."""

from __future__ import annotations

import asyncio
import unittest
from collections.abc import Awaitable, Callable
from contextlib import suppress
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.global_connect.api import (
    GlobalConnectClient,
    GlobalConnectConnectionError,
    GlobalConnectProtocolError,
)
from custom_components.global_connect.models import ModuleType, SerialConfiguration

Handler = Callable[[str, asyncio.StreamWriter], Awaitable[None]]

pytestmark = pytest.mark.usefixtures("socket_enabled")


class FakeGlobalConnect:
    """Small carriage-return framed test server."""

    def __init__(self, handler: Handler) -> None:
        self._handler = handler
        self.server: asyncio.Server | None = None
        self.commands: list[str] = []

    async def start(self) -> int:
        self.server = await asyncio.start_server(self._client, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def close(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()

    async def _client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        try:
            while True:
                raw = await reader.readuntil(b"\r")
                command = raw[:-1].decode("ascii")
                self.commands.append(command)
                await self._handler(command, writer)
        except asyncio.IncompleteReadError:
            pass
        finally:
            writer.close()
            with suppress(TimeoutError):
                await asyncio.wait_for(writer.wait_closed(), timeout=1)


class ClientTests(unittest.IsolatedAsyncioTestCase):
    """Verify command framing, correlation, events, and errors."""

    # Python 3.14's ProactorEventLoop fallback socketpair can be unavailable in
    # restricted Windows test environments; TCP behavior is identical here.
    loop_factory = asyncio.SelectorEventLoop

    async def asyncSetUp(self) -> None:
        self.fake: FakeGlobalConnect | None = None
        self.client: GlobalConnectClient | None = None

    async def asyncTearDown(self) -> None:
        if self.client is not None:
            await self.client.async_close()
        if self.fake is not None:
            await self.fake.close()

    async def test_get_version_and_devices(self) -> None:
        async def handler(command: str, writer: asyncio.StreamWriter) -> None:
            if command == "getversion":
                writer.write(b"710-4003-05\r")
            elif command == "getdevices":
                writer.write(b"device,0,0 MODULE\rdevice,1,6 RELAY_SPST_3A\rendlistdevices\r")
            await writer.drain()

        self.fake = FakeGlobalConnect(handler)
        port = await self.fake.start()
        self.client = GlobalConnectClient("127.0.0.1", port)

        self.assertEqual(await self.client.async_get_version(), "710-4003-05")
        capabilities = await self.client.async_get_devices()
        self.assertEqual(len(capabilities), 2)
        self.assertIs(capabilities[1].module_type, ModuleType.RELAY)
        self.assertEqual(capabilities[1].ports, 6)

    async def test_commands_are_serialized(self) -> None:
        active = 0
        max_active = 0

        async def handler(command: str, writer: asyncio.StreamWriter) -> None:
            nonlocal active, max_active
            active += 1
            max_active = max(max_active, active)
            await asyncio.sleep(0.01)
            address = command.split(",", 1)[1]
            writer.write(f"state,{address},0\r".encode())
            await writer.drain()
            active -= 1

        self.fake = FakeGlobalConnect(handler)
        port = await self.fake.start()
        self.client = GlobalConnectClient("127.0.0.1", port)

        states = await asyncio.wait_for(
            asyncio.gather(
                self.client.async_get_state(1, 1),
                self.client.async_get_state(1, 2),
            ),
            timeout=2,
        )
        self.assertEqual(states, [0, 0])
        self.assertEqual(max_active, 1)

    async def test_unsolicited_state_notification(self) -> None:
        event = asyncio.Event()
        values: list[int] = []

        async def handler(command: str, writer: asyncio.StreamWriter) -> None:
            if command == "getstate,1:1,notify":
                writer.write(b"state,1:1,0\r")
                await writer.drain()
                await asyncio.sleep(0.01)
                writer.write(b"state,1:1,1\r")
                await writer.drain()

        self.fake = FakeGlobalConnect(handler)
        port = await self.fake.start()
        self.client = GlobalConnectClient("127.0.0.1", port)

        def callback(value: int) -> None:
            values.append(value)
            if value == 1:
                event.set()

        unsubscribe = await self.client.async_subscribe_state(1, 1, callback)
        await asyncio.wait_for(event.wait(), 1)
        unsubscribe()
        self.assertEqual(values, [0, 1])

    async def test_device_error_is_raised(self) -> None:
        async def handler(command: str, writer: asyncio.StreamWriter) -> None:
            del command
            writer.write(b"ERR RO002\r")
            await writer.drain()

        self.fake = FakeGlobalConnect(handler)
        port = await self.fake.start()
        self.client = GlobalConnectClient("127.0.0.1", port)
        with self.assertRaisesRegex(GlobalConnectProtocolError, "RO002"):
            await self.client.async_set_state(1, 1, 2)

    async def test_set_serial_configuration(self) -> None:
        """Set serial configuration with the documented command and parse confirmation."""

        async def handler(command: str, writer: asyncio.StreamWriter) -> None:
            self.assertEqual(
                command,
                "set_SERIAL,1:1,19200,FLOW_HARDWARE,PARITY_EVEN,STOPBITS_2",
            )
            writer.write(b"SERIAL,1:1,19200,FLOW_HARDWARE,PARITY_EVEN,STOPBITS_2\r")
            await writer.drain()

        self.fake = FakeGlobalConnect(handler)
        port = await self.fake.start()
        self.client = GlobalConnectClient("127.0.0.1", port)
        requested = SerialConfiguration(
            baudrate=19_200,
            flow_control="FLOW_HARDWARE",
            parity="PARITY_EVEN",
            stop_bits="STOPBITS_2",
        )

        self.assertEqual(
            await self.client.async_set_serial_configuration(requested),
            requested,
        )

    async def test_reject_invalid_serial_configuration_before_connecting(self) -> None:
        """Reject values outside the Unified TCP API before any network I/O."""
        self.client = GlobalConnectClient("127.0.0.1", 9)
        with self.assertRaisesRegex(ValueError, "baud rate"):
            await self.client.async_set_serial_configuration(
                SerialConfiguration(
                    baudrate=230_400,
                    flow_control="FLOW_NONE",
                    parity="PARITY_NO",
                    stop_bits="STOPBITS_1",
                ),
            )

    async def test_reject_unconfirmed_serial_configuration(self) -> None:
        """Reject a confirmation that does not match the requested configuration."""

        async def handler(command: str, writer: asyncio.StreamWriter) -> None:
            del command
            writer.write(b"SERIAL,1:1,9600,FLOW_NONE,PARITY_NO,STOPBITS_1\r")
            await writer.drain()

        self.fake = FakeGlobalConnect(handler)
        port = await self.fake.start()
        self.client = GlobalConnectClient("127.0.0.1", port)

        with self.assertRaises(GlobalConnectProtocolError):
            await self.client.async_set_serial_configuration(
                SerialConfiguration(
                    baudrate=19_200,
                    flow_control="FLOW_NONE",
                    parity="PARITY_NO",
                    stop_bits="STOPBITS_1",
                ),
            )

    async def test_timeout_discards_stream_before_next_command(self) -> None:
        attempts = 0

        async def handler(command: str, writer: asyncio.StreamWriter) -> None:
            nonlocal attempts
            self.assertEqual(command, "getversion")
            attempts += 1
            if attempts == 2:
                writer.write(b"710-4003-05\r")
                await writer.drain()

        self.fake = FakeGlobalConnect(handler)
        port = await self.fake.start()
        self.client = GlobalConnectClient("127.0.0.1", port, timeout=0.05)

        with self.assertRaises(GlobalConnectConnectionError):
            await self.client.async_get_version()
        self.assertEqual(await self.client.async_get_version(), "710-4003-05")
        self.assertEqual(attempts, 2)

    async def test_reconnect_retries_and_recovers(self) -> None:
        """Retry a lost subscribed connection and stop after recovery."""
        self.client = GlobalConnectClient("127.0.0.1", 9)
        self.client.async_connect = AsyncMock(
            side_effect=[GlobalConnectConnectionError("offline"), None],
        )
        with patch("custom_components.global_connect.api.asyncio.sleep", AsyncMock()) as sleep:
            await self.client._async_reconnect_loop()
        sleep.assert_awaited_once()
        self.assertEqual(self.client.async_connect.await_count, 2)


if __name__ == "__main__":
    unittest.main()
