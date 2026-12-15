"""Sensor inputs for Global Connect IR ports."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import GlobalConnectConfigEntry, GlobalConnectEntity
from .models import IrMode, ModuleType

SCAN_INTERVAL = timedelta(seconds=30)
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GlobalConnectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensor-input entities."""
    del hass
    runtime = entry.runtime_data
    if runtime.module_type is not ModuleType.IR:
        return
    async_add_entities(
        GlobalConnectBinarySensor(entry, port, mode)
        for port, mode in runtime.ir_modes.items()
        if mode in (IrMode.SENSOR, IrMode.SENSOR_NOTIFY)
    )


class GlobalConnectBinarySensor(GlobalConnectEntity, BinarySensorEntity):
    """One bistate sensor input."""

    def __init__(
        self,
        entry: GlobalConnectConfigEntry,
        port: int,
        mode: IrMode,
    ) -> None:
        """Initialize a sensor input."""
        super().__init__(entry)
        self._port = port
        self._mode = mode
        identity = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{identity}_sensor_{port}"
        self._attr_translation_key = "sensor_input"
        self._attr_translation_placeholders = {"number": str(port)}
        self._attr_should_poll = mode is IrMode.SENSOR

    @property
    def is_on(self) -> bool | None:
        """Return the cached input state."""
        state = self._runtime.states.get(self._port)
        return None if state is None else state == 1

    async def async_update(self) -> None:
        """Poll a port that is not configured for notifications."""
        if self._mode is IrMode.SENSOR:
            await self._runtime.async_refresh_state(self._port)
