"""Regression tests for the Global Connect config flow module."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

CONFIG_FLOW = Path(__file__).parents[1] / "custom_components" / "global_connect" / "config_flow.py"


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

    def test_discovery_steps_remain_on_config_flow(self) -> None:
        """Keep DHCP and confirmation steps on the config flow, not its options flow."""
        tree = ast.parse(CONFIG_FLOW.read_text(encoding="utf-8"))
        classes = {
            node.name: {item.name for item in node.body if isinstance(item, ast.FunctionDef)}
            | {item.name for item in node.body if isinstance(item, ast.AsyncFunctionDef)}
            for node in tree.body
            if isinstance(node, ast.ClassDef)
        }

        self.assertIn("async_step_dhcp", classes["GlobalConnectConfigFlow"])
        self.assertIn("async_step_confirm", classes["GlobalConnectConfigFlow"])
        self.assertNotIn("async_step_dhcp", classes["GlobalConnectOptionsFlow"])


if __name__ == "__main__":
    unittest.main()
