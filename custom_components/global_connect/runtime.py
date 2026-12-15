"""Runtime state for one Global Connect config entry."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

from .api import GlobalConnectClient
from .models import Capability, IrMode, ModuleType, SerialConfiguration

UpdateCallback = Callable[[], None]

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class GlobalConnectRuntime:
    """Live connection, capabilities, and cached state for one module."""

    client: GlobalConnectClient
    firmware: str = "unknown"
    capability: Capability | None = None
    ir_modes: dict[int, IrMode] = field(default_factory=dict)
    states: dict[int, int] = field(default_factory=dict)
    serial_configuration: SerialConfiguration | None = None
    _listeners: set[UpdateCallback] = field(default_factory=set)
    _unsubscribers: list[Callable[[], None]] = field(default_factory=list)
    _unavailable_logged: bool = False

    @property
    def available(self) -> bool:
        """Return connection availability."""
        return self.client.connected

    @property
    def module_type(self) -> ModuleType | None:
        """Return the functional module type."""
        return self.capability.module_type if self.capability is not None else None

    @property
    def model(self) -> str:
        """Return a capability-derived model name without guessing hardware identity."""
        capability = self.capability
        if capability is None:
            return "Global Connect module"
        if capability.module_type is ModuleType.IR:
            return f"Global Connect IR ({capability.ports}-port)"
        if capability.module_type is ModuleType.RELAY:
            return f"Global Connect Relay ({capability.ports}-port)"
        if capability.module_type is ModuleType.SERIAL:
            return "Global Connect Serial"
        if capability.module_type is ModuleType.SWITCH:
            return "Global Connect HDMI switch"
        return f"Global Connect {capability.module_type.value}"

    async def async_initialize(self) -> None:
        """Connect, identify capabilities, and initialize cached state."""
        await self.client.async_connect()
        self.firmware = await self.client.async_get_version()
        capabilities = await self.client.async_get_devices()
        self.capability = next(
            (capability for capability in capabilities if capability.module == 1),
            None,
        )
        if self.capability is None:
            raise ValueError("Global Connect endpoint reported no functional module")

        self._unsubscribers.append(
            self.client.async_add_availability_callback(self._handle_availability),
        )

        if self.module_type is ModuleType.RELAY:
            for port in range(1, self.capability.ports + 1):
                unsubscribe = await self.client.async_subscribe_state(
                    1,
                    port,
                    partial(self.update_state, port),
                )
                self._unsubscribers.append(unsubscribe)
        elif self.module_type is ModuleType.IR:
            for port in range(1, self.capability.ports + 1):
                mode = await self.client.async_get_ir_mode(port)
                self.ir_modes[port] = mode
                if mode is IrMode.SENSOR:
                    self.states[port] = await self.client.async_get_state(1, port)
                elif mode is IrMode.SENSOR_NOTIFY:
                    unsubscribe = await self.client.async_subscribe_state(
                        1,
                        port,
                        partial(self.update_state, port),
                    )
                    self._unsubscribers.append(unsubscribe)
        elif self.module_type is ModuleType.SERIAL:
            self.serial_configuration = await self.client.async_get_serial_configuration()

    async def async_shutdown(self) -> None:
        """Release listeners and close the API connection."""
        while self._unsubscribers:
            self._unsubscribers.pop()()
        await self.client.async_close()

    async def async_refresh_state(self, port: int) -> None:
        """Refresh one polled sensor state."""
        self.update_state(port, await self.client.async_get_state(1, port))

    async def async_set_serial_configuration(
        self,
        configuration: SerialConfiguration,
    ) -> SerialConfiguration:
        """Apply and cache serial settings for a serial module."""
        if self.module_type is not ModuleType.SERIAL:
            raise ValueError("The connected module is not a serial module")
        confirmed = await self.client.async_set_serial_configuration(configuration)
        self.serial_configuration = confirmed
        self._notify()
        return confirmed

    def update_state(self, port: int, state: int) -> None:
        """Update a cached port state and notify entities."""
        self.states[port] = state
        self._notify()

    def add_listener(self, callback: UpdateCallback) -> Callable[[], None]:
        """Register a runtime update listener."""
        self._listeners.add(callback)

        def _unsubscribe() -> None:
            self._listeners.discard(callback)

        return _unsubscribe

    def _notify(self) -> None:
        """Notify entity listeners."""
        for callback in tuple(self._listeners):
            callback()

    def _handle_availability(self, available: bool) -> None:  # noqa: FBT001
        """Log availability transitions once and notify runtime listeners."""
        if available:
            if self._unavailable_logged:
                _LOGGER.info("The Global Connect module is available again")
                self._unavailable_logged = False
        elif not self._unavailable_logged:
            _LOGGER.info("The Global Connect module is unavailable")
            self._unavailable_logged = True
        self._notify()
