"""Global Connect integration setup."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .entity import GlobalConnectConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GlobalConnectConfigEntry,
) -> None:
    """Set up Global Connect from a config entry."""
    from homeassistant.config_entries import ConfigEntryNotReady
    from homeassistant.const import CONF_HOST, CONF_PORT

    from .api import GlobalConnectClient, GlobalConnectError
    from .const import DEFAULT_PORT, PLATFORMS
    from .runtime import GlobalConnectRuntime

    client = GlobalConnectClient(
        entry.data[CONF_HOST],
        entry.data.get(CONF_PORT, DEFAULT_PORT),
    )
    runtime = GlobalConnectRuntime(client)
    try:
        await runtime.async_initialize()
    except (GlobalConnectError, ValueError) as err:
        await client.async_close()
        raise ConfigEntryNotReady(
            translation_domain="global_connect",
            translation_key="cannot_connect",
        ) from err

    entry.runtime_data = runtime
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(
    hass: HomeAssistant,
    entry: GlobalConnectConfigEntry,
) -> None:
    """Unload a Global Connect config entry."""
    from .const import PLATFORMS

    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
    await entry.runtime_data.async_shutdown()

