"""Relay switches for Global Connect."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import GlobalConnectConfigEntry, GlobalConnectEntity
from .models import ModuleType

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GlobalConnectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up relay entities."""
    del hass
    runtime = entry.runtime_data
    capability = runtime.capability
    if capability is None or runtime.module_type is not ModuleType.RELAY:
        return
    async_add_entities(GlobalConnectRelay(entry, port) for port in range(1, capability.ports + 1))


class GlobalConnectRelay(GlobalConnectEntity, SwitchEntity):
    """One normally-open SPST relay."""

    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(self, entry: GlobalConnectConfigEntry, port: int) -> None:
        """Initialize a relay."""
        super().__init__(entry)
        self._port = port
        identity = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{identity}_relay_{port}"
        self._attr_translation_key = "relay"
        self._attr_translation_placeholders = {"number": str(port)}

    @property
    def is_on(self) -> bool | None:
        """Return confirmed relay state."""
        state = self._runtime.states.get(self._port)
        return None if state is None else state == 1

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Close the relay."""
        del kwargs
        state = await self._runtime.client.async_set_state(1, self._port, 1)
        self._runtime.update_state(self._port, state)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Open the relay."""
        del kwargs
        state = await self._runtime.client.async_set_state(1, self._port, 0)
        self._runtime.update_state(self._port, state)
