"""Protocol models for Global Connect modules."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

SERIAL_BAUDRATE_MIN: Final = 300
SERIAL_BAUDRATE_MAX: Final = 115_200
SERIAL_FLOW_CONTROLS: Final = ("FLOW_NONE", "FLOW_HARDWARE")
SERIAL_PARITIES: Final = ("PARITY_NO", "PARITY_ODD", "PARITY_EVEN")
SERIAL_STOP_BITS: Final = ("STOPBITS_1", "STOPBITS_2")


class ModuleType(StrEnum):
    """Functional module types returned by getdevices."""

    HOST = "MODULE"
    IR = "IR"
    SERIAL = "SERIAL"
    RELAY = "RELAY"
    SENSOR = "SENSOR"
    SWITCH = "SWITCH"


class IrMode(StrEnum):
    """Global Connect IR port modes."""

    EMITTER = "IR"
    BLASTER = "IR_BLASTER"
    SENSOR = "SENSOR"
    SENSOR_NOTIFY = "SENSOR_NOTIFY"
    SERIAL = "SERIAL"
    RECEIVER = "RECEIVER"


@dataclass(frozen=True, slots=True)
class Capability:
    """One getdevices capability record."""

    module: int
    ports: int
    module_type: ModuleType
    subtype: str | None = None


@dataclass(frozen=True, slots=True)
class SerialConfiguration:
    """Serial module configuration."""

    baudrate: int
    flow_control: str
    parity: str
    stop_bits: str | None


@dataclass(frozen=True, slots=True)
class ReceivedIrCode:
    """IR code received from a Global Connect IR input or learner."""

    frequency: int
    timings_us: tuple[int, ...]


_DEVICE_RE = re.compile(
    r"^device,(?P<module>\d+),(?P<ports>\d+) "
    r"(?P<kind>MODULE|IR|SERIAL|RELAY|SENSOR|SWITCH)(?:_(?P<subtype>.+))?$",
)
_STATE_RE = re.compile(r"^state,(?P<module>\d+):(?P<port>\d+),(?P<state>\d+)$")
_IR_MODE_RE = re.compile(r"^IR,(?P<module>\d+):(?P<port>\d+),(?P<mode>[A-Z0-9_]+)$")


def parse_capability(line: str) -> Capability:
    """Parse one getdevices response line."""
    match = _DEVICE_RE.fullmatch(line)
    if match is None:
        raise ValueError(f"Invalid device capability: {line}")
    return Capability(
        module=int(match["module"]),
        ports=int(match["ports"]),
        module_type=ModuleType(match["kind"]),
        subtype=match["subtype"],
    )


def parse_state(line: str) -> tuple[int, int, int]:
    """Parse a state response."""
    match = _STATE_RE.fullmatch(line)
    if match is None:
        raise ValueError(f"Invalid state response: {line}")
    return int(match["module"]), int(match["port"]), int(match["state"])


def parse_ir_mode(line: str) -> tuple[int, int, IrMode]:
    """Parse an IR port mode response."""
    match = _IR_MODE_RE.fullmatch(line)
    if match is None:
        raise ValueError(f"Invalid IR mode response: {line}")
    return int(match["module"]), int(match["port"]), IrMode(match["mode"])


def parse_serial_configuration(line: str) -> SerialConfiguration:
    """Parse a SERIAL response for a Global Connect serial module."""
    parts = line.split(",")
    if len(parts) not in (5, 6) or parts[0] != "SERIAL" or parts[1] != "1:1":
        raise ValueError(f"Invalid serial configuration: {line}")
    return SerialConfiguration(
        baudrate=int(parts[2]),
        flow_control=parts[3],
        parity=parts[4],
        stop_bits=parts[5] if len(parts) == 6 else None,
    )


def parse_received_ir_code(line: str) -> ReceivedIrCode:
    """Convert a Global Cache-format sendir record to microsecond timings."""
    parts = line.split(",")
    if len(parts) < 8 or parts[0] != "sendir":
        raise ValueError(f"Invalid received IR code: {line}")

    frequency = int(parts[3])
    pulse_counts = [int(value) for value in parts[6:]]
    if len(pulse_counts) % 2:
        raise ValueError("Received IR code contains an odd number of pulse counts")

    timings: list[int] = []
    for index, count in enumerate(pulse_counts):
        microseconds = round(count * 1_000_000 / frequency)
        timings.append(microseconds if index % 2 == 0 else -microseconds)
    return ReceivedIrCode(frequency=frequency, timings_us=tuple(timings))


def timings_to_pulse_counts(frequency: int, timings_us: list[int]) -> list[int]:
    """Convert alternating signed microsecond timings to Global Cache pulse counts."""
    if not 15_000 <= frequency <= 500_000:
        raise ValueError("Carrier frequency must be between 15000 and 500000 Hz")
    if not timings_us or len(timings_us) % 2:
        raise ValueError("IR timings must contain complete pulse/space pairs")

    pulse_counts: list[int] = []
    for index, timing in enumerate(timings_us):
        if timing == 0 or (index % 2 == 0 and timing < 0) or (index % 2 == 1 and timing > 0):
            raise ValueError("IR timings must alternate positive pulses and negative spaces")
        duration = abs(timing)
        if duration < 80:
            raise ValueError("Every IR pulse and space must be at least 80 microseconds")
        count = round(duration * frequency / 1_000_000)
        if not 4 <= count <= 50_000:
            raise ValueError("IR pulse count is outside the Global Connect range")
        pulse_counts.append(count)
    return pulse_counts
