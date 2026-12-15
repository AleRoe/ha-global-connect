# Changelog

All notable changes to this project will be documented in this file.

The project uses semantic versioning. The version in
`custom_components/global_connect/manifest.json` must match each release tag.

## Unreleased

### Changed

- Aligned the integration with the current Home Assistant Bronze quality rules.
- Moved Linux lint, type, test, coverage, hassfest, and Marketplace validation to
  GitHub Actions.
- Replaced the project artwork with the canonical Global Caché brand icon and logo.
- Removed unused protocol methods and redundant constants.
- Corrected manifest connectivity metadata to describe the network transport used
  by both the management and serial-bridge connections.
- Added explicit platform update limits, translated entity names and infrared
  errors, and transition-only availability logging.
- Renamed the displayed integration to `Global Caché Global Connect` while
  retaining the stable `global_connect` domain.

### Added

- Initial asynchronous Unified TCP client.
- DHCP and manual configuration flows.
- Native relay, binary sensor, and infrared entities.
- Reconnection, command serialization, unsolicited event handling, diagnostics,
  tests, and Marketplace/HACS metadata.
- Home Assistant serial-port registration for GC232 modules.
- A translated options flow for GC232 baud rate, flow control, parity, and stop bits.
- A reconfiguration flow for changing and validating a module's host and API port.
- Runtime, entity, diagnostics, serial-discovery, reconnect, setup, and unload tests.
