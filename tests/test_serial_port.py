"""Tests for the Home Assistant serial bridge URL."""

from __future__ import annotations

import unittest

from custom_components.global_connect.serial_port import build_serial_bridge_url


class SerialPortTests(unittest.TestCase):
    """Verify socket URLs exposed to Home Assistant serial consumers."""

    def test_hostname(self) -> None:
        self.assertEqual(
            build_serial_bridge_url("gc232.local", 4999),
            "socket://gc232.local:4999",
        )

    def test_ipv6_address(self) -> None:
        self.assertEqual(
            build_serial_bridge_url("2001:db8::1", 4999),
            "socket://[2001:db8::1]:4999",
        )


if __name__ == "__main__":
    unittest.main()
