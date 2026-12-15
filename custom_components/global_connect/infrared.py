"""Native infrared emitters and receivers for Global Connect."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.infrared import (
    InfraredCommand,
    InfraredEmitterEntity,
    InfraredReceivedSignal,
    InfraredReceiverEntity,
)
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import GlobalConnectClient, GlobalConnectError
from .const import DEFAULT_PORT
from .entity import GlobalConnectConfigEntry, GlobalConnectEntity
from .models import IrMode, ModuleType, ReceivedIrCode

if TYPE_CHECKING:
    from collections.abc import Callable


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GlobalConnectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up native infrared entities."""
    del hass
    runtime = entry.runtime_data
    if runtime.module_type is not ModuleType.IR:
        return

    entities: list[GlobalConnectEntity] = []
    for port, mode in runtime.ir_modes.items():
        if mode in (IrMode.EMITTER, IrMode.BLASTER):
            entities.append(GlobalConnectInfraredEmitter(entry, port))
        elif mode is IrMode.RECEIVER:
            entities.append(GlobalConnectInfraredReceiver(entry, port))
    async_add_entities(entities)


class GlobalConnectInfraredEmitter(GlobalConnectEntity, InfraredEmitterEntity):
    """One Global Connect IR emitter or blaster port."""

    def __init__(self, entry: GlobalConnectConfigEntry, port: int) -> None:
        """Initialize an IR emitter."""
        super().__init__(entry)
        self._port = port
        identity = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{identity}_ir_emitter_{port}"
        self._attr_name = f"IR output {port}"

    async def async_send_command(self, command: InfraredCommand) -> None:
        """Convert a native infrared command and transmit it."""
        frequency = command.modulation
        if frequency is None:
            raise HomeAssistantError("Global Connect requires a carrier frequency")
        timings = list(command.get_raw_timings())
        try:
            await self._runtime.client.async_send_ir(
                self._port,
                frequency,
                timings,
            )
        except (GlobalConnectError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err


class GlobalConnectInfraredReceiver(GlobalConnectEntity, InfraredReceiverEntity):
    """One Global Connect IR receiver using a dedicated TCP session."""

    def __init__(self, entry: GlobalConnectConfigEntry, port: int) -> None:
        """Initialize an IR receiver."""
        super().__init__(entry)
        self._port = port
        self._receiver_client = GlobalConnectClient(
            entry.data[CONF_HOST],
            entry.data.get(CONF_PORT, DEFAULT_PORT),
        )
        self._unsubscribe_receive: Callable[[], None] | None = None
        identity = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{identity}_ir_receiver_{port}"
        self._attr_name = f"IR input {port}"

    @property
    def available(self) -> bool:
        """Return receiver-session availability."""
        return self._runtime.available and self._receiver_client.connected

    async def async_added_to_hass(self) -> None:
        """Open a dedicated session so firmware's fixed reported port is unambiguous."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._receiver_client.async_add_availability_callback(
                lambda _available: self.async_write_ha_state(),
            ),
        )
        try:
            self._unsubscribe_receive = await self._receiver_client.async_subscribe_ir(
                self._port,
                self._handle_received,
            )
        except GlobalConnectError as err:
            raise HomeAssistantError(str(err)) from err

    async def async_will_remove_from_hass(self) -> None:
        """Disable the receive session and close its connection."""
        if self._unsubscribe_receive is not None:
            self._unsubscribe_receive()
            self._unsubscribe_receive = None
        await self._receiver_client.async_close()
        await super().async_will_remove_from_hass()

    @callback
    def _handle_received(self, code: ReceivedIrCode) -> None:
        """Pass received timings into Home Assistant's infrared domain."""
        self._handle_received_signal(
            InfraredReceivedSignal(
                timings=list(code.timings_us),
                modulation=code.frequency,
            ),
        )
