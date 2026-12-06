"""Regression tests for the Global Connect config flow module."""

from __future__ import annotations

import ast
from pathlib import Path
import unittest


CONFIG_FLOW = (
    Path(__file__).parents[1]
    / "custom_components"
    / "global_connect"
    / "config_flow.py"
)


class ConfigFlowSourceTest(unittest.TestCase):
    """Protect imports that Home Assistant resolves before a flow starts."""

    def test_dhcp_service_info_uses_current_helper_module(self) -> None:
        """Import DHCP discovery data from its current Home Assistant module."""
        tree = ast.parse(CONFIG_FLOW.read_text(encoding="utf-8"))
        imports = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and any(alias.name == "DhcpServiceInfo" for alias in node.names)
        }

        self.assertEqual(imports, {"homeassistant.helpers.service_info.dhcp"})


if __name__ == "__main__":
    unittest.main()
