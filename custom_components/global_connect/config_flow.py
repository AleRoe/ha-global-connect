"""Config flow for Global Connect."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from .api import GlobalConnectClient, GlobalConnectError
from .const import (
    CONF_MAC,
    CONF_SERIAL_BAUDRATE,
    CONF_SERIAL_FLOW_CONTROL,
    CONF_SERIAL_PARITY,
    CONF_SERIAL_STOP_BITS,
    DEFAULT_PORT,
    DOMAIN,
    SERIAL_STOP_BITS_UNCHANGED,
)
from .models import (
    SERIAL_BAUDRATE_MAX,
    SERIAL_BAUDRATE_MIN,
    SERIAL_FLOW_CONTROLS,
    SERIAL_PARITIES,
    SERIAL_STOP_BITS,
    Capability,
    ModuleType,
    SerialConfiguration,
)

USER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): str,
        probatio.Optional(CONF_PORT, default=DEFAULT_PORT): int,
    }
)

SERIAL_OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_SERIAL_BAUDRATE): NumberSelector(
            NumberSelectorConfig(
                min=SERIAL_BAUDRATE_MIN,
                max=SERIAL_BAUDRATE_MAX,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="bit/s",
            )
        ),
        probatio.Required(CONF_SERIAL_FLOW_CONTROL): SelectSelector(
            SelectSelectorConfig(
                options=list(SERIAL_FLOW_CONTROLS),
                translation_key="serial_flow_control",
            )
        ),
        probatio.Required(CONF_SERIAL_PARITY): SelectSelector(
            SelectSelectorConfig(
                options=list(SERIAL_PARITIES),
                translation_key="serial_parity",
            )
        ),
        probatio.Required(CONF_SERIAL_STOP_BITS): SelectSelector(
            SelectSelectorConfig(
                options=[SERIAL_STOP_BITS_UNCHANGED, *SERIAL_STOP_BITS],
                translation_key="serial_stop_bits",
            )
        ),
    }
)


@dataclass(frozen=True, slots=True)
class _ProbeResult:
    """Validated module details."""

    firmware: str
    capability: Capability

    @property
    def title(self) -> str:
        """Return a capability-derived flow title."""
        return f"Global Connect {self.capability.module_type.value}"


class GlobalConnectConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a Global Connect config flow."""

    VERSION = 1
    MINOR_VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> GlobalConnectOptionsFlow:
        """Create the options flow."""
        del config_entry
        return GlobalConnectOptionsFlow()

    def __init__(self) -> None:
        """Initialize the flow."""
        self._discovery: DhcpServiceInfo | None = None
        self._probe: _ProbeResult | None = None

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle manual setup."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = user_input[CONF_PORT]
            if not 1 <= port <= 65_535:
                errors[CONF_PORT] = "invalid_port"
            else:
                try:
                    probe = await _async_probe(host, port)
                except GlobalConnectError:
                    errors["base"] = "cannot_connect"
                except ValueError:
                    errors["base"] = "unsupported_device"
                else:
                    unique_id = f"{host.lower()}:{port}"
                    await self.async_set_unique_id(unique_id)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=f"{probe.title} ({host})",
                        data={CONF_HOST: host, CONF_PORT: port},
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=USER_SCHEMA,
            errors=errors,
        )

    async def async_step_dhcp(self, discovery_info: DhcpServiceInfo) -> ConfigFlowResult:
        """Handle Home Assistant DHCP discovery."""
        self._discovery = discovery_info
        unique_id = discovery_info.macaddress.lower()
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured(
            updates={
                CONF_HOST: discovery_info.ip,
                CONF_PORT: DEFAULT_PORT,
                CONF_MAC: discovery_info.macaddress,
            }
        )
        self.context["title_placeholders"] = {"name": discovery_info.hostname}
        try:
            self._probe = await _async_probe(discovery_info.ip, DEFAULT_PORT)
        except GlobalConnectError:
            return self.async_abort(reason="cannot_connect")
        except ValueError:
            return self.async_abort(reason="unsupported_device")
        return await self.async_step_confirm()

    async def async_step_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Confirm a discovered module."""
        if self._discovery is None or self._probe is None:
            return self.async_abort(reason="missing_discovery_info")
        if user_input is not None:
            return self.async_create_entry(
                title=f"{self._probe.title} ({self._discovery.ip})",
                data={
                    CONF_HOST: self._discovery.ip,
                    CONF_PORT: DEFAULT_PORT,
                    CONF_MAC: self._discovery.macaddress,
                },
            )
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={
                "host": self._discovery.ip,
                "model": self._probe.capability.module_type.value,
            },
        )


class GlobalConnectOptionsFlow(OptionsFlowWithReload):
    """Configure serial settings for a GC232 entry."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Manage serial module options."""
        runtime = getattr(self.config_entry, "runtime_data", None)
        if runtime is None:
            return self.async_abort(reason="not_loaded")
        if runtime.module_type is not ModuleType.SERIAL or runtime.serial_configuration is None:
            return self.async_abort(reason="not_serial_module")

        errors: dict[str, str] = {}
        if user_input is not None:
            stop_bits = user_input[CONF_SERIAL_STOP_BITS]
            baudrate = int(user_input[CONF_SERIAL_BAUDRATE])
            configuration = SerialConfiguration(
                baudrate=baudrate,
                flow_control=user_input[CONF_SERIAL_FLOW_CONTROL],
                parity=user_input[CONF_SERIAL_PARITY],
                stop_bits=(None if stop_bits == SERIAL_STOP_BITS_UNCHANGED else stop_bits),
            )
            try:
                await runtime.async_set_serial_configuration(configuration)
            except GlobalConnectError:
                errors["base"] = "cannot_connect"
            except ValueError:
                errors["base"] = "invalid_serial_configuration"
            else:
                return self.async_create_entry(data={**user_input, CONF_SERIAL_BAUDRATE: baudrate})

        current = runtime.serial_configuration
        suggested_values = {
            CONF_SERIAL_BAUDRATE: current.baudrate,
            CONF_SERIAL_FLOW_CONTROL: current.flow_control,
            CONF_SERIAL_PARITY: current.parity,
            CONF_SERIAL_STOP_BITS: current.stop_bits or SERIAL_STOP_BITS_UNCHANGED,
            **self.config_entry.options,
        }
        if user_input is not None:
            suggested_values.update(user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                SERIAL_OPTIONS_SCHEMA,
                suggested_values,
            ),
            errors=errors,
        )


async def _async_probe(host: str, port: int) -> _ProbeResult:
    """Connect and validate that the endpoint is a supported functional module."""
    client = GlobalConnectClient(host, port)
    try:
        await client.async_connect()
        firmware = await client.async_get_version()
        capabilities = await client.async_get_devices()
    finally:
        await client.async_close()
    capability = next((item for item in capabilities if item.module == 1), None)
    if capability is None:
        raise ValueError("No functional module reported")
    return _ProbeResult(firmware, capability)
