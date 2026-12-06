"""Global Connect integration setup."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Any

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType

    from .entity import GlobalConnectConfigEntry
    from .models import SerialConfiguration


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up integration-wide serial port discovery."""
    del config
    from .serial_discovery import async_setup_serial_discovery

    async_setup_serial_discovery(hass)
    return True


def _serial_configuration_from_options(
    options: Mapping[str, Any],
) -> tuple[SerialConfiguration, bool] | None:
    """Build desired serial settings and whether stop bits are authoritative."""
    if not options:
        return None

    from .const import (
        CONF_SERIAL_BAUDRATE,
        CONF_SERIAL_FLOW_CONTROL,
        CONF_SERIAL_PARITY,
        CONF_SERIAL_STOP_BITS,
        SERIAL_STOP_BITS_UNCHANGED,
    )
    from .models import SerialConfiguration

    stop_bits = options[CONF_SERIAL_STOP_BITS]
    configure_stop_bits = stop_bits != SERIAL_STOP_BITS_UNCHANGED
    return (
        SerialConfiguration(
            baudrate=int(options[CONF_SERIAL_BAUDRATE]),
            flow_control=options[CONF_SERIAL_FLOW_CONTROL],
            parity=options[CONF_SERIAL_PARITY],
            stop_bits=stop_bits if configure_stop_bits else None,
        ),
        configure_stop_bits,
    )


def _serial_configuration_differs(
    current: SerialConfiguration,
    desired: SerialConfiguration,
    *,
    configure_stop_bits: bool,
) -> bool:
    """Return whether the desired options require a device write."""
    return (
        current.baudrate != desired.baudrate
        or current.flow_control != desired.flow_control
        or current.parity != desired.parity
        or (configure_stop_bits and current.stop_bits != desired.stop_bits)
    )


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
    from .serial_discovery import async_notify_serial_ports_changed

    client = GlobalConnectClient(
        entry.data[CONF_HOST],
        entry.data.get(CONF_PORT, DEFAULT_PORT),
    )
    runtime = GlobalConnectRuntime(client)
    try:
        await runtime.async_initialize()
        if (
            runtime.serial_configuration is not None
            and (desired_settings := _serial_configuration_from_options(entry.options)) is not None
        ):
            desired, configure_stop_bits = desired_settings
            if _serial_configuration_differs(
                runtime.serial_configuration,
                desired,
                configure_stop_bits=configure_stop_bits,
            ):
                await runtime.async_set_serial_configuration(desired)
    except (GlobalConnectError, ValueError) as err:
        await client.async_close()
        raise ConfigEntryNotReady(
            translation_domain="global_connect",
            translation_key="cannot_connect",
        ) from err

    entry.runtime_data = runtime
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if runtime.serial_configuration is not None:
        async_notify_serial_ports_changed(hass)


async def async_unload_entry(
    hass: HomeAssistant,
    entry: GlobalConnectConfigEntry,
) -> None:
    """Unload a Global Connect config entry."""
    from .const import PLATFORMS
    from .serial_discovery import async_notify_serial_ports_changed

    is_serial = entry.runtime_data.serial_configuration is not None
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
    await entry.runtime_data.async_shutdown()
    if is_serial:
        async_notify_serial_ports_changed(hass)
