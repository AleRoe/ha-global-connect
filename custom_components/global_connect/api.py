"""Asynchronous Global Cache Unified TCP client."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

from .models import (
    SERIAL_BAUDRATE_MAX,
    SERIAL_BAUDRATE_MIN,
    SERIAL_FLOW_CONTROLS,
    SERIAL_PARITIES,
    SERIAL_STOP_BITS,
    Capability,
    IrMode,
    ReceivedIrCode,
    SerialConfiguration,
    parse_capability,
    parse_ir_mode,
    parse_received_ir_code,
    parse_serial_configuration,
    parse_state,
    timings_to_pulse_counts,
)

_LOGGER = logging.getLogger(__name__)
_ERROR_PREFIX: Final = "ERR "
DEFAULT_PORT: Final = 4998
DEFAULT_TIMEOUT: Final = 5.0
DEFAULT_RECONNECT_DELAY: Final = 1.0
MAX_RECONNECT_DELAY: Final = 60.0

StateCallback = Callable[[int], None]
IrCallback = Callable[[ReceivedIrCode], None]
AvailabilityCallback = Callable[[bool], None]


class GlobalConnectError(Exception):
    """Base Global Connect client error."""


class GlobalConnectConnectionError(GlobalConnectError):
    """Connection to a Global Connect module failed."""


class GlobalConnectProtocolError(GlobalConnectError):
    """The module returned an invalid or error response."""

    def __init__(self, response: str) -> None:
        """Initialize an API error."""
        self.response = response
        super().__init__(response)


class GlobalConnectBusyError(GlobalConnectProtocolError):
    """An IR port is busy transmitting another code."""


@dataclass(slots=True)
class _PendingRequest:
    """One serialized command waiting for its response."""

    future: asyncio.Future[list[str]]
    prefixes: tuple[str, ...]
    terminator: str | None = None
    lines: list[str] = field(default_factory=list)

    def consume(self, line: str) -> bool:
        """Consume a line and return whether the request is complete."""
        if self.terminator is not None:
            if line == self.terminator:
                return True
            if line.startswith(self.prefixes):
                self.lines.append(line)
                return False
            return False

        if line.startswith(self.prefixes):
            self.lines.append(line)
            return True
        return False


class GlobalConnectClient:
    """Persistent, reconnecting Unified TCP API client."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        *,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        """Initialize the client."""
        self.host = host
        self.port = port
        self.timeout = timeout

        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._reconnect_task: asyncio.Task[None] | None = None
        self._connect_lock = asyncio.Lock()
        self._command_lock = asyncio.Lock()
        self._pending: _PendingRequest | None = None
        self._closing = False
        self._connected = False
        self._next_ir_id = 1

        self._state_callbacks: dict[tuple[int, int], set[StateCallback]] = {}
        self._ir_callbacks: dict[int, set[IrCallback]] = {}
        self._availability_callbacks: set[AvailabilityCallback] = set()

    @property
    def connected(self) -> bool:
        """Return whether the command connection is open."""
        return self._connected

    async def async_connect(self) -> None:
        """Open the TCP connection and restore connection-scoped subscriptions."""
        async with self._connect_lock:
            if self._writer is not None and not self._writer.is_closing():
                return
            self._closing = False
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port),
                    timeout=self.timeout,
                )
            except (TimeoutError, OSError) as err:
                raise GlobalConnectConnectionError(
                    f"Unable to connect to {self.host}:{self.port}"
                ) from err

            self._reader = reader
            self._writer = writer
            self._reader_task = asyncio.create_task(
                self._async_reader_loop(reader, writer),
                name=f"global_connect_reader_{self.host}",
            )
            self._set_connected(True)
            await self._async_restore_subscriptions()

    async def async_close(self) -> None:
        """Close the connection and stop reconnecting."""
        self._closing = True
        if self._reconnect_task is not None:
            self._reconnect_task.cancel()
            await asyncio.gather(self._reconnect_task, return_exceptions=True)
            self._reconnect_task = None

        reader_task = self._reader_task
        self._reader_task = None
        if reader_task is not None and reader_task is not asyncio.current_task():
            reader_task.cancel()
            await asyncio.gather(reader_task, return_exceptions=True)

        writer = self._writer
        self._reader = None
        self._writer = None
        if writer is not None:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=1)
            except TimeoutError, OSError:
                pass
        self._fail_pending(GlobalConnectConnectionError("Connection closed"))
        self._set_connected(False)

    async def async_get_version(self) -> str:
        """Return firmware version."""
        return (await self._async_request("getversion", prefixes=("710-",)))[0]

    async def async_get_devices(self) -> list[Capability]:
        """Return capabilities reported by getdevices."""
        lines = await self._async_request(
            "getdevices",
            prefixes=("device,",),
            terminator="endlistdevices",
        )
        return [parse_capability(line) for line in lines]

    async def async_get_network(self) -> str:
        """Return the raw read-only network configuration response."""
        return (await self._async_request("get_NET,0:1", prefixes=("NET,0:1,",)))[0]

    async def async_get_ir_mode(self, port: int) -> IrMode:
        """Return an IR port mode."""
        line = (
            await self._async_request(
                f"get_IR,1:{port}",
                prefixes=(f"IR,1:{port},",),
            )
        )[0]
        return parse_ir_mode(line)[2]

    async def async_get_state(self, module: int, port: int) -> int:
        """Return relay, sensor, or switch state."""
        line = (
            await self._async_request(
                f"getstate,{module}:{port}",
                prefixes=(f"state,{module}:{port},",),
            )
        )[0]
        return parse_state(line)[2]

    async def async_set_state(
        self,
        module: int,
        port: int,
        state: int,
        *,
        period_ms: int | None = None,
    ) -> int:
        """Set relay or HDMI switch state and return confirmed state."""
        command = f"setstate,{module}:{port},{state}"
        if period_ms is not None:
            if not 1 <= period_ms <= 4_294_967_295:
                raise ValueError("Relay period must be between 1 and 4294967295 ms")
            command = f"{command},{period_ms}"
        line = (await self._async_request(command, prefixes=(f"state,{module}:{port},",)))[0]
        return parse_state(line)[2]

    async def async_get_serial_configuration(self) -> SerialConfiguration:
        """Return serial module configuration."""
        line = (await self._async_request("get_SERIAL,1:1", prefixes=("SERIAL,1:1,",)))[0]
        return parse_serial_configuration(line)

    async def async_set_serial_configuration(
        self,
        configuration: SerialConfiguration,
    ) -> SerialConfiguration:
        """Set and return the confirmed serial module configuration."""
        if (
            isinstance(configuration.baudrate, bool)
            or not isinstance(configuration.baudrate, int)
            or not SERIAL_BAUDRATE_MIN <= configuration.baudrate <= SERIAL_BAUDRATE_MAX
        ):
            raise ValueError(
                f"Serial baud rate must be between {SERIAL_BAUDRATE_MIN} and {SERIAL_BAUDRATE_MAX}"
            )
        if configuration.flow_control not in SERIAL_FLOW_CONTROLS:
            raise ValueError("Unsupported serial flow control")
        if configuration.parity not in SERIAL_PARITIES:
            raise ValueError("Unsupported serial parity")
        if configuration.stop_bits is not None and configuration.stop_bits not in SERIAL_STOP_BITS:
            raise ValueError("Unsupported serial stop bits")

        command = ",".join(
            (
                "set_SERIAL",
                "1:1",
                str(configuration.baudrate),
                configuration.flow_control,
                configuration.parity,
            )
        )
        if configuration.stop_bits is not None:
            command = f"{command},{configuration.stop_bits}"
        line = (await self._async_request(command, prefixes=("SERIAL,1:1,",)))[0]
        confirmed = parse_serial_configuration(line)
        if (
            confirmed.baudrate != configuration.baudrate
            or confirmed.flow_control != configuration.flow_control
            or confirmed.parity != configuration.parity
            or (
                configuration.stop_bits is not None
                and confirmed.stop_bits != configuration.stop_bits
            )
        ):
            raise GlobalConnectProtocolError(line)
        return confirmed

    async def async_send_ir(
        self,
        port: int,
        frequency: int,
        timings_us: list[int],
        *,
        repeat: int = 1,
    ) -> None:
        """Transmit raw alternating pulse/space timings."""
        if not 1 <= port <= 3:
            raise ValueError("IR port must be between 1 and 3")
        if not 1 <= repeat <= 20:
            raise ValueError("IR repeat count must be between 1 and 20")
        pulse_counts = timings_to_pulse_counts(frequency, timings_us)
        ir_id = self._next_ir_id
        self._next_ir_id = 1 if ir_id == 65_535 else ir_id + 1
        command = ",".join(
            [
                "sendir",
                f"1:{port}",
                str(ir_id),
                str(frequency),
                str(repeat),
                "1",
                *(str(value) for value in pulse_counts),
            ]
        )
        lines = await self._async_request(
            command,
            prefixes=(f"completeir,1:{port},{ir_id}", "busyir"),
        )
        if lines[0] == "busyir":
            raise GlobalConnectBusyError("busyir")

    async def async_stop_ir(self, port: int) -> None:
        """Stop an active IR transmission."""
        await self._async_request(f"stopir,1:{port}", prefixes=(f"stopir,1:{port}",))

    async def async_subscribe_state(
        self,
        module: int,
        port: int,
        callback: StateCallback,
    ) -> Callable[[], None]:
        """Subscribe to connection-scoped state notifications."""
        await self.async_connect()
        address = (module, port)
        callbacks = self._state_callbacks.setdefault(address, set())
        first = not callbacks
        callbacks.add(callback)
        if first:
            line = (
                await self._async_request(
                    f"getstate,{module}:{port},notify",
                    prefixes=(f"state,{module}:{port},",),
                )
            )[0]
            callback(parse_state(line)[2])

        def _unsubscribe() -> None:
            registered = self._state_callbacks.get(address)
            if registered is None:
                return
            registered.discard(callback)
            if not registered:
                self._state_callbacks.pop(address, None)

        return _unsubscribe

    async def async_subscribe_ir(
        self,
        port: int,
        callback: IrCallback,
    ) -> Callable[[], None]:
        """Enable IR receive on this dedicated client connection."""
        await self.async_connect()
        callbacks = self._ir_callbacks.setdefault(port, set())
        first = not callbacks
        callbacks.add(callback)
        if first:
            await self._async_request(
                f"receiveIR,1:{port},enabled",
                prefixes=(f"receiveIR,1:{port},enabled",),
            )

        def _unsubscribe() -> None:
            registered = self._ir_callbacks.get(port)
            if registered is None:
                return
            registered.discard(callback)
            if not registered:
                self._ir_callbacks.pop(port, None)

        return _unsubscribe

    def async_add_availability_callback(
        self,
        callback: AvailabilityCallback,
    ) -> Callable[[], None]:
        """Register a connection availability callback."""
        self._availability_callbacks.add(callback)

        def _unsubscribe() -> None:
            self._availability_callbacks.discard(callback)

        return _unsubscribe

    async def _async_request(
        self,
        command: str,
        *,
        prefixes: tuple[str, ...],
        terminator: str | None = None,
    ) -> list[str]:
        """Send one serialized command and await its response."""
        async with self._command_lock:
            await self.async_connect()
            if self._writer is None:
                raise GlobalConnectConnectionError("Connection is not open")
            loop = asyncio.get_running_loop()
            future: asyncio.Future[list[str]] = loop.create_future()
            pending = _PendingRequest(future, prefixes, terminator)
            self._pending = pending
            try:
                self._writer.write(f"{command}\r".encode("ascii"))
                await self._writer.drain()
                return await asyncio.wait_for(future, timeout=self.timeout)
            except TimeoutError as err:
                self._writer.close()
                raise GlobalConnectConnectionError(f"Timed out waiting for {command}") from err
            except (ConnectionError, OSError) as err:
                self._writer.close()
                raise GlobalConnectConnectionError(f"Connection failed during {command}") from err
            finally:
                if self._pending is pending:
                    self._pending = None

    async def _async_reader_loop(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """Read framed responses and unsolicited events."""
        try:
            while not self._closing:
                raw = await reader.readuntil(b"\r")
                line = raw[:-1].decode("ascii")
                pending = self._pending
                if line.startswith(_ERROR_PREFIX) and pending is not None:
                    self._pending = None
                    if not pending.future.done():
                        pending.future.set_exception(GlobalConnectProtocolError(line))
                    continue
                if pending is not None and pending.consume(line):
                    self._pending = None
                    if not pending.future.done():
                        pending.future.set_result(pending.lines)
                    continue
                self._dispatch_unsolicited(line)
        except (asyncio.IncompleteReadError, ConnectionError, OSError) as err:
            if not self._closing:
                _LOGGER.debug("Global Connect connection lost: %s", err)
        except asyncio.CancelledError:
            raise
        finally:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=1)
            except TimeoutError, OSError:
                pass
            if not self._closing and self._writer is writer:
                self._reader = None
                self._writer = None
                self._fail_pending(GlobalConnectConnectionError("Connection lost"))
                self._set_connected(False)
                self._schedule_reconnect()

    def _dispatch_unsolicited(self, line: str) -> None:
        """Dispatch a state or IR receive message."""
        if line.startswith("state,"):
            try:
                module, port, state = parse_state(line)
            except ValueError:
                _LOGGER.debug("Ignoring malformed state event: %s", line)
                return
            for callback in tuple(self._state_callbacks.get((module, port), ())):
                callback(state)
            return

        if line.startswith("sendir,") and self._ir_callbacks:
            try:
                received = parse_received_ir_code(line)
            except ValueError:
                _LOGGER.debug("Ignoring malformed received IR code")
                return
            # Firmware reports received codes as port 1. A dedicated client per
            # receiver port preserves the actual port through session context.
            for callbacks in tuple(self._ir_callbacks.values()):
                for callback in tuple(callbacks):
                    callback(received)
            return

        _LOGGER.debug("Ignoring unmatched Global Connect response: %s", line)

    async def _async_restore_subscriptions(self) -> None:
        """Restore modes that are scoped to a TCP connection."""
        if self._writer is None:
            return
        commands = [f"getstate,{module}:{port},notify\r" for module, port in self._state_callbacks]
        commands.extend(f"receiveIR,1:{port},enabled\r" for port in self._ir_callbacks)
        if commands:
            self._writer.write("".join(commands).encode("ascii"))
            await self._writer.drain()

    def _schedule_reconnect(self) -> None:
        """Schedule background reconnect while subscriptions exist."""
        if self._closing or not (self._state_callbacks or self._ir_callbacks):
            return
        if self._reconnect_task is not None and not self._reconnect_task.done():
            return
        self._reconnect_task = asyncio.create_task(
            self._async_reconnect_loop(),
            name=f"global_connect_reconnect_{self.host}",
        )

    async def _async_reconnect_loop(self) -> None:
        """Reconnect with bounded exponential backoff."""
        delay = DEFAULT_RECONNECT_DELAY
        while not self._closing:
            try:
                await self.async_connect()
            except GlobalConnectConnectionError:
                await asyncio.sleep(delay)
                delay = min(delay * 2, MAX_RECONNECT_DELAY)
            else:
                return

    def _fail_pending(self, error: Exception) -> None:
        """Fail the current command, if any."""
        pending = self._pending
        self._pending = None
        if pending is not None and not pending.future.done():
            pending.future.set_exception(error)

    def _set_connected(self, connected: bool) -> None:
        """Set and announce connection availability."""
        if self._connected == connected:
            return
        self._connected = connected
        for callback in tuple(self._availability_callbacks):
            callback(connected)
