"""Tests for Global Connect protocol parsing and conversion."""

from __future__ import annotations

import unittest

from custom_components.global_connect.models import (
    IrMode,
    ModuleType,
    parse_capability,
    parse_ir_mode,
    parse_received_ir_code,
    parse_serial_configuration,
    parse_state,
    timings_to_pulse_counts,
)


class ProtocolModelTests(unittest.TestCase):
    """Verify documented Global Connect response formats."""

    def test_parse_relay_capability(self) -> None:
        capability = parse_capability("device,1,6 RELAY_SPST_3A")
        self.assertEqual(capability.module, 1)
        self.assertEqual(capability.ports, 6)
        self.assertIs(capability.module_type, ModuleType.RELAY)
        self.assertEqual(capability.subtype, "SPST_3A")

    def test_parse_ir_capability(self) -> None:
        capability = parse_capability("device,1,3 IR_OUT")
        self.assertIs(capability.module_type, ModuleType.IR)
        self.assertEqual(capability.subtype, "OUT")

    def test_parse_state_and_ir_mode(self) -> None:
        self.assertEqual(parse_state("state,1:2,1"), (1, 2, 1))
        self.assertEqual(parse_ir_mode("IR,1:3,IR_BLASTER"), (1, 3, IrMode.BLASTER))

    def test_parse_serial_configuration(self) -> None:
        config = parse_serial_configuration(
            "SERIAL,1:1,115200,FLOW_NONE,PARITY_NO,STOPBITS_1"
        )
        self.assertEqual(config.baudrate, 115200)
        self.assertEqual(config.flow_control, "FLOW_NONE")
        self.assertEqual(config.stop_bits, "STOPBITS_1")

    def test_ir_round_trip(self) -> None:
        counts = timings_to_pulse_counts(40_000, [2400, -600, 1200, -600])
        self.assertEqual(counts, [96, 24, 48, 24])
        received = parse_received_ir_code("sendir,1:1,1,40000,1,1,96,24,48,24")
        self.assertEqual(received.frequency, 40_000)
        self.assertEqual(received.timings_us, (2400, -600, 1200, -600))

    def test_reject_invalid_ir_timing(self) -> None:
        with self.assertRaisesRegex(ValueError, "alternate"):
            timings_to_pulse_counts(40_000, [600, 600])
        with self.assertRaisesRegex(ValueError, "80 microseconds"):
            timings_to_pulse_counts(40_000, [50, -100])


if __name__ == "__main__":
    unittest.main()

