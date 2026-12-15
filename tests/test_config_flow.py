"""Tests for the Global Connect config and options flows."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import SOURCE_DHCP, SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from pytest_homeassistant.common import MockConfigEntry

from custom_components.global_connect import config_flow
from custom_components.global_connect.api import GlobalConnectConnectionError
from custom_components.global_connect.const import (
    CONF_MAC,
    CONF_SERIAL_BAUDRATE,
    CONF_SERIAL_FLOW_CONTROL,
    CONF_SERIAL_PARITY,
    CONF_SERIAL_STOP_BITS,
    DEFAULT_PORT,
    DOMAIN,
)
from custom_components.global_connect.models import (
    Capability,
    ModuleType,
    SerialConfiguration,
)

HOST = "192.0.2.10"
MAC = "001122334455"
USER_INPUT = {CONF_HOST: HOST, CONF_PORT: DEFAULT_PORT}
SERIAL_OPTIONS = {
    CONF_SERIAL_BAUDRATE: 19_200,
    CONF_SERIAL_FLOW_CONTROL: "hardware",
    CONF_SERIAL_PARITY: "even",
    CONF_SERIAL_STOP_BITS: "two",
}
IR_CAPABILITY = Capability(1, 3, ModuleType.IR, "OUT")
PROBE = config_flow._ProbeResult(IR_CAPABILITY)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


def _dhcp_info() -> DhcpServiceInfo:
    """Return DHCP discovery data for a Global Connect module."""
    return DhcpServiceInfo(ip=HOST, hostname="globalcache_test", macaddress=MAC)


async def _start_user_flow(hass: HomeAssistant) -> dict:
    """Start and return the user flow."""
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
    )


async def test_user_flow_success(hass: HomeAssistant) -> None:
    """Create a manually configured entry after probing the module."""
    result = await _start_user_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}

    with (
        patch.object(config_flow, "_async_probe", AsyncMock(return_value=PROBE)),
        patch("custom_components.global_connect.async_setup_entry", AsyncMock()),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"Global Connect IR ({HOST})"
    assert result["data"] == USER_INPUT
    assert result["result"].unique_id is None


async def test_user_flow_invalid_port_recovers(hass: HomeAssistant) -> None:
    """Reject an invalid port and accept corrected input."""
    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: HOST, CONF_PORT: 0},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_PORT: "invalid_port"}

    with (
        patch.object(config_flow, "_async_probe", AsyncMock(return_value=PROBE)),
        patch("custom_components.global_connect.async_setup_entry", AsyncMock()),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    ("error", "error_key"),
    [
        (GlobalConnectConnectionError("offline"), "cannot_connect"),
        (ValueError("unsupported"), "unsupported_device"),
    ],
)
async def test_user_flow_probe_error_recovers(
    hass: HomeAssistant,
    error: Exception,
    error_key: str,
) -> None:
    """Show probe failures and allow the user to retry."""
    result = await _start_user_flow(hass)
    probe = AsyncMock(side_effect=[error, PROBE])
    with patch.object(config_flow, "_async_probe", probe):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": error_key}

        with patch("custom_components.global_connect.async_setup_entry", AsyncMock()):
            result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_duplicate(hass: HomeAssistant) -> None:
    """Abort when host and port already belong to an entry."""
    MockConfigEntry(domain=DOMAIN, data=USER_INPUT).add_to_hass(hass)

    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure_flow_success(hass: HomeAssistant) -> None:
    """Validate the new endpoint, preserve identity data, and reload the entry."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Old module",
        unique_id=MAC,
        data={CONF_HOST: "192.0.2.20", CONF_PORT: DEFAULT_PORT, CONF_MAC: MAC},
    )
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    with (
        patch.object(config_flow, "_async_probe", AsyncMock(return_value=PROBE)),
        patch("custom_components.global_connect.async_setup_entry", AsyncMock()),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {CONF_HOST: HOST, CONF_PORT: DEFAULT_PORT, CONF_MAC: MAC}
    assert entry.title == f"Global Connect IR ({HOST})"


async def test_reconfigure_flow_invalid_port_recovers(hass: HomeAssistant) -> None:
    """Keep the reconfigure form open until a valid endpoint is supplied."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: HOST, CONF_PORT: 0},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_PORT: "invalid_port"}


@pytest.mark.parametrize(
    ("error", "error_key"),
    [
        (GlobalConnectConnectionError("offline"), "cannot_connect"),
        (ValueError("unsupported"), "unsupported_device"),
    ],
)
async def test_reconfigure_probe_error(
    hass: HomeAssistant,
    error: Exception,
    error_key: str,
) -> None:
    """Report endpoint validation failures without changing the saved entry."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    with patch.object(config_flow, "_async_probe", AsyncMock(side_effect=error)):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error_key}


async def test_reconfigure_rejects_another_entry_endpoint(hass: HomeAssistant) -> None:
    """Do not allow reconfiguration to claim another entry's host and port."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.0.2.20", CONF_PORT: DEFAULT_PORT},
    )
    entry.add_to_hass(hass)
    MockConfigEntry(domain=DOMAIN, data=USER_INPUT).add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_dhcp_flow_success(hass: HomeAssistant) -> None:
    """Confirm DHCP discovery and create an entry with its MAC unique ID."""
    with patch.object(config_flow, "_async_probe", AsyncMock(return_value=PROBE)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_DHCP},
            data=_dhcp_info(),
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert result["description_placeholders"] == {"host": HOST, "model": "IR"}

    with patch("custom_components.global_connect.async_setup_entry", AsyncMock()):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == MAC
    assert result["data"] == {
        CONF_HOST: HOST,
        CONF_PORT: DEFAULT_PORT,
        CONF_MAC: MAC,
    }


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (GlobalConnectConnectionError("offline"), "cannot_connect"),
        (ValueError("unsupported"), "unsupported_device"),
    ],
)
async def test_dhcp_probe_error(
    hass: HomeAssistant,
    error: Exception,
    reason: str,
) -> None:
    """Abort discovery when its device cannot be validated."""
    with patch.object(config_flow, "_async_probe", AsyncMock(side_effect=error)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_DHCP},
            data=_dhcp_info(),
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason


async def test_dhcp_updates_known_entry(hass: HomeAssistant) -> None:
    """Update the address of an entry rediscovered by MAC address."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=MAC,
        data={CONF_HOST: "192.0.2.20", CONF_PORT: DEFAULT_PORT, CONF_MAC: MAC},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=_dhcp_info(),
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST


async def test_dhcp_matches_manual_entry(hass: HomeAssistant) -> None:
    """Do not offer discovery for a manually configured host and port."""
    MockConfigEntry(domain=DOMAIN, data=USER_INPUT).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=_dhcp_info(),
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_confirm_without_discovery(hass: HomeAssistant) -> None:
    """Abort a stale confirmation step without discovery state."""
    flow = config_flow.GlobalConnectConfigFlow()
    flow.hass = hass
    flow.handler = DOMAIN
    flow.flow_id = "test"
    flow.context = {"source": SOURCE_DHCP}

    result = await flow.async_step_confirm()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "missing_discovery_info"


def _serial_runtime() -> SimpleNamespace:
    """Return a loaded serial runtime for options-flow tests."""
    return SimpleNamespace(
        module_type=ModuleType.SERIAL,
        serial_configuration=SerialConfiguration(9_600, "FLOW_NONE", "PARITY_NO", "STOPBITS_1"),
        async_set_serial_configuration=AsyncMock(),
    )


def _options_entry(hass: HomeAssistant, runtime: object | None) -> MockConfigEntry:
    """Add and return a config entry for options-flow tests."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.runtime_data = runtime
    entry.add_to_hass(hass)
    return entry


async def test_options_flow_not_loaded(hass: HomeAssistant) -> None:
    """Abort options when the entry has no runtime data."""
    entry = _options_entry(hass, None)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_loaded"


async def test_options_flow_not_serial(hass: HomeAssistant) -> None:
    """Abort options for a non-serial module."""
    runtime = SimpleNamespace(module_type=ModuleType.IR, serial_configuration=None)
    entry = _options_entry(hass, runtime)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_serial_module"


async def test_options_flow_success(hass: HomeAssistant) -> None:
    """Show current serial settings and apply new ones."""
    runtime = _serial_runtime()
    entry = _options_entry(hass, runtime)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    with patch("custom_components.global_connect.async_setup_entry", AsyncMock()):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            SERIAL_OPTIONS,
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == SERIAL_OPTIONS
    runtime.async_set_serial_configuration.assert_awaited_once_with(
        SerialConfiguration(19_200, "FLOW_HARDWARE", "PARITY_EVEN", "STOPBITS_2"),
    )


@pytest.mark.parametrize(
    ("error", "error_key"),
    [
        (GlobalConnectConnectionError("offline"), "cannot_connect"),
        (ValueError("invalid"), "invalid_serial_configuration"),
    ],
)
async def test_options_flow_error_recovers(
    hass: HomeAssistant,
    error: Exception,
    error_key: str,
) -> None:
    """Show serial write errors and accept corrected input."""
    runtime = _serial_runtime()
    runtime.async_set_serial_configuration.side_effect = [error, None]
    entry = _options_entry(hass, runtime)
    result = await hass.config_entries.options.async_init(entry.entry_id)

    with patch("custom_components.global_connect.async_setup_entry", AsyncMock()):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            SERIAL_OPTIONS,
        )
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": error_key}

        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            SERIAL_OPTIONS,
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_options_flow_rejects_missing_settings(hass: HomeAssistant) -> None:
    """Abort if option translation unexpectedly produces no configuration."""
    entry = _options_entry(hass, _serial_runtime())
    result = await hass.config_entries.options.async_init(entry.entry_id)

    with patch.object(config_flow, "serial_configuration_from_options", return_value=None):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            SERIAL_OPTIONS,
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_serial_module"


async def test_probe_success_and_cleanup() -> None:
    """Probe version and capabilities and always close the client."""
    client = AsyncMock()
    client.async_get_version.return_value = "710-4003-05"
    client.async_get_devices.return_value = [IR_CAPABILITY]

    with patch.object(config_flow, "GlobalConnectClient", return_value=client):
        result = await config_flow._async_probe(HOST, DEFAULT_PORT)

    assert result == PROBE
    client.async_connect.assert_awaited_once()
    client.async_close.assert_awaited_once()


async def test_probe_rejects_missing_functional_module() -> None:
    """Reject an endpoint that reports no module-one capability."""
    client = AsyncMock()
    client.async_get_devices.return_value = [Capability(0, 0, ModuleType.HOST)]

    with (
        patch.object(config_flow, "GlobalConnectClient", return_value=client),
        pytest.raises(ValueError, match="No functional module"),
    ):
        await config_flow._async_probe(HOST, DEFAULT_PORT)

    client.async_close.assert_awaited_once()
