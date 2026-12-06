"""Translate Home Assistant serial options to Unified TCP values."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from .const import (
    CONF_SERIAL_BAUDRATE,
    CONF_SERIAL_FLOW_CONTROL,
    CONF_SERIAL_PARITY,
    CONF_SERIAL_STOP_BITS,
    SERIAL_FLOW_CONTROL_HARDWARE,
    SERIAL_FLOW_CONTROL_NONE,
    SERIAL_PARITY_EVEN,
    SERIAL_PARITY_NONE,
    SERIAL_PARITY_ODD,
    SERIAL_STOP_BITS_ONE,
    SERIAL_STOP_BITS_TWO,
    SERIAL_STOP_BITS_UNCHANGED,
)
from .models import SerialConfiguration

if TYPE_CHECKING:
    from collections.abc import Mapping

SERIAL_FLOW_CONTROL_OPTIONS: Final = (
    SERIAL_FLOW_CONTROL_NONE,
    SERIAL_FLOW_CONTROL_HARDWARE,
)
SERIAL_PARITY_OPTIONS: Final = (
    SERIAL_PARITY_NONE,
    SERIAL_PARITY_ODD,
    SERIAL_PARITY_EVEN,
)
SERIAL_STOP_BITS_OPTIONS: Final = (
    SERIAL_STOP_BITS_UNCHANGED,
    SERIAL_STOP_BITS_ONE,
    SERIAL_STOP_BITS_TWO,
)

_FLOW_TO_PROTOCOL: Final = {
    SERIAL_FLOW_CONTROL_NONE: "FLOW_NONE",
    SERIAL_FLOW_CONTROL_HARDWARE: "FLOW_HARDWARE",
}
_PARITY_TO_PROTOCOL: Final = {
    SERIAL_PARITY_NONE: "PARITY_NO",
    SERIAL_PARITY_ODD: "PARITY_ODD",
    SERIAL_PARITY_EVEN: "PARITY_EVEN",
}
_STOP_BITS_TO_PROTOCOL: Final = {
    SERIAL_STOP_BITS_UNCHANGED: None,
    SERIAL_STOP_BITS_ONE: "STOPBITS_1",
    SERIAL_STOP_BITS_TWO: "STOPBITS_2",
}
_FLOW_FROM_PROTOCOL: Final = {
    "FLOW_NONE": SERIAL_FLOW_CONTROL_NONE,
    "FLOW_HARDWARE": SERIAL_FLOW_CONTROL_HARDWARE,
}
_PARITY_FROM_PROTOCOL: Final = {
    "PARITY_NO": SERIAL_PARITY_NONE,
    "PARITY_ODD": SERIAL_PARITY_ODD,
    "PARITY_EVEN": SERIAL_PARITY_EVEN,
}
_STOP_BITS_FROM_PROTOCOL: Final = {
    None: SERIAL_STOP_BITS_UNCHANGED,
    "STOPBITS_1": SERIAL_STOP_BITS_ONE,
    "STOPBITS_2": SERIAL_STOP_BITS_TWO,
}


def serial_configuration_from_options(
    options: Mapping[str, Any],
) -> tuple[SerialConfiguration, bool] | None:
    """Build protocol settings and whether stop bits are authoritative."""
    if not options:
        return None

    stop_bits = _STOP_BITS_TO_PROTOCOL[options[CONF_SERIAL_STOP_BITS]]
    return (
        SerialConfiguration(
            baudrate=int(options[CONF_SERIAL_BAUDRATE]),
            flow_control=_FLOW_TO_PROTOCOL[options[CONF_SERIAL_FLOW_CONTROL]],
            parity=_PARITY_TO_PROTOCOL[options[CONF_SERIAL_PARITY]],
            stop_bits=stop_bits,
        ),
        stop_bits is not None,
    )


def serial_options_from_configuration(
    configuration: SerialConfiguration,
) -> dict[str, int | str]:
    """Convert protocol settings to Home Assistant option values."""
    return {
        CONF_SERIAL_BAUDRATE: configuration.baudrate,
        CONF_SERIAL_FLOW_CONTROL: _FLOW_FROM_PROTOCOL[configuration.flow_control],
        CONF_SERIAL_PARITY: _PARITY_FROM_PROTOCOL[configuration.parity],
        CONF_SERIAL_STOP_BITS: _STOP_BITS_FROM_PROTOCOL[configuration.stop_bits],
    }
