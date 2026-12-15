"""Tests for Home Assistant serial option translation."""

from __future__ import annotations

import unittest

from custom_components.global_connect.models import SerialConfiguration
from custom_components.global_connect.serial_settings import (
    serial_configuration_from_options,
    serial_options_from_configuration,
)


class SerialSettingsTests(unittest.TestCase):
    """Verify UI values remain separate from Unified TCP values."""

    def test_options_to_protocol_configuration(self) -> None:
        """Translate selector IDs to documented protocol tokens."""
        settings = serial_configuration_from_options(
            {
                "baudrate": 19200,
                "flow_control": "hardware",
                "parity": "even",
                "stop_bits": "two",
            },
        )

        self.assertEqual(
            settings,
            (
                SerialConfiguration(19200, "FLOW_HARDWARE", "PARITY_EVEN", "STOPBITS_2"),
                True,
            ),
        )

    def test_protocol_configuration_to_options(self) -> None:
        """Translate a device response to selector IDs."""
        self.assertEqual(
            serial_options_from_configuration(
                SerialConfiguration(9600, "FLOW_NONE", "PARITY_NO", None),
            ),
            {
                "baudrate": 9600,
                "flow_control": "none",
                "parity": "none",
                "stop_bits": "unchanged",
            },
        )


if __name__ == "__main__":
    unittest.main()
