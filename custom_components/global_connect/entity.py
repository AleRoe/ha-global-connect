"""Shared entity support for Global Connect."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import CONF_MAC, DOMAIN
from .runtime import GlobalConnectRuntime

type GlobalConnectConfigEntry = ConfigEntry[GlobalConnectRuntime]


class GlobalConnectEntity(Entity):
    """Base entity backed by a Global Connect runtime."""

    _attr_has_entity_name = True

    def __init__(self, entry: GlobalConnectConfigEntry) -> None:
        """Initialize the entity."""
        self._entry = entry
        self._runtime = entry.runtime_data

    @property
    def available(self) -> bool:
        """Return whether the module command connection is available."""
        return self._runtime.available

    @property
    def device_info(self) -> DeviceInfo:
        """Return module device information."""
        identity = self._entry.unique_id or self._entry.entry_id
        connections: set[tuple[str, str]] = set()
        if mac := self._entry.data.get(CONF_MAC):
            connections.add((CONNECTION_NETWORK_MAC, mac))
        return DeviceInfo(
            identifiers={(DOMAIN, identity)},
            connections=connections,
            manufacturer="Global Caché",
            model=self._runtime.model,
            name=self._entry.title,
            sw_version=self._runtime.firmware,
            configuration_url=f"http://{self._entry.data[CONF_HOST]}",
        )

    async def async_added_to_hass(self) -> None:
        """Subscribe to runtime changes."""
        await super().async_added_to_hass()
        self.async_on_remove(self._runtime.add_listener(self.async_write_ha_state))
