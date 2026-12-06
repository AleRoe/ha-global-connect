# Global Connect for Home Assistant

An asynchronous custom integration for Global Cache Global Connect modules using the documented Unified TCP API.

## Supported test hardware

| Module | Verified capability model | Home Assistant representation |
|---|---|---|
| GC232 | One RS232 bridge | Device and diagnostics; no generic entity is created because the attached serial device defines the meaningful controls |
| GCIR3 | Three configurable IR/sensor ports | Native infrared emitter or receiver entities for IR modes; binary sensors for sensor modes |
| GCRL3A | Six normally-open SPST relays | Six switch entities |

The integration reads `getdevices` and, for IR hardware, `get_IR` at setup. Entity counts and types therefore come from the connected module instead of model-name assumptions.

## Requirements

- Home Assistant 2026.12.0 or newer.
- One config entry per Global Connect module/IP address.
- TCP port 4998 reachable from Home Assistant.
- For GC232 payload traffic, TCP port 4999 reachable from the client that uses the serial bridge.

## Installation

<!-- ha-marketplace:exclude-start -->

### Marketplace/HACS-compatible repository

1. Open **Settings > Marketplace**.
2. Open the menu and choose **Custom repositories**.
3. Add `https://github.com/AleRoe/ha-global-connect` as an **Integration** repository.
4. Open **Global Connect** and select **Download**.
5. Restart Home Assistant if Marketplace requests it.

On Home Assistant 2026.11 and newer, the built-in Marketplace replaces the former HACS custom integration while retaining the same repository layout and `hacs.json` metadata.

### Manual test installation

Copy `custom_components/global_connect` into the Home Assistant configuration directory under the same path, then restart Home Assistant.

<!-- ha-marketplace:exclude-end -->

## Configuration

Open **Settings > Devices & services > Add integration > Global Connect** and enter the hostname or IP address of one module. The config flow connects to TCP port 4998, reads the firmware and capabilities, and refuses endpoints that do not report a functional module.

DHCP discovery matches the documented `GlobalCache_*` hostname. Discovery uses the DHCP data Home Assistant already collects; the integration does not start a competing network scanner.

## Runtime behavior

- Commands are serialized because the protocol provides no request ID for most responses.
- A persistent reader separates command responses from unsolicited state and IR messages.
- Relay and notification-enabled sensor ports use TCP `notify` subscriptions.
- Lost connections reconnect with bounded exponential backoff and restore connection-scoped subscriptions.
- IR receiver ports use one dedicated TCP session each because current firmware reports received codes as port 1 regardless of the actual input. Session context preserves the correct entity association.
- IR commands use Home Assistant's native `infrared` domain. Device-specific IR integrations can therefore use the GCIR3 without this integration inventing or storing command names.

## Known limitations

- The GC232 exposes a transparent serial bridge, not a standardized appliance model. Creating switches, media players, or other entities without the attached device's protocol would be incorrect, so this release exposes configuration only through diagnostics.
- Changing IR port mode is intentionally not exposed. Configure emitter, blaster, sensor, sensor-notify, or receiver mode in the module's supported configuration interface, then reload the config entry.
- UDP multicast sensor notification setup is not changed. The integration uses TCP notifications when the port reports `SENSOR_NOTIFY`.
- The Unified TCP API requires complete IR pulse/space pairs (`IR006` rejects an uneven count). Native infrared commands that omit the final space are rejected rather than padded with an undocumented value; such commands must be normalized by their producer.
- HDMI modules are parsed by the API profile but are not exposed as entities in this hardware-focused release because no GCHMX3 is available for verification.
- Manual setup uses `host:port` as its config-entry unique ID because the Unified TCP API does not expose a MAC address. DHCP-discovered entries use the real MAC address. Moving a manually configured module to another address therefore requires removing and adding that entry again.
- The included icon is original project artwork, not an official Global Caché logo.

## Diagnostics and privacy

Diagnostics include firmware, reported capability, IR modes, cached binary states, and serial configuration. They intentionally omit the host address and MAC address.

## Development checks

The included standard-library tests exercise protocol parsing, IR conversion, command serialization, multi-line responses, unsolicited state updates, and device errors:

```text
python -m unittest discover -s tests -v
```

The GitHub workflow also defines HACS/Marketplace and hassfest validation. Full Home Assistant config-flow and entity tests require the Home Assistant test environment and are not executable with only the Python standard library.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development and release workflow.

## Deployment plan

1. Run the offline test suite and repository validators.
2. Copy or install the integration without adding a config entry.
3. Restart Home Assistant if requested and confirm no integration import errors.
4. Add one module at a time, beginning with read-only GC232 or GCIR3 capability detection.
5. Confirm the discovered entity count and port modes.
6. Test one unused GCRL3A relay before connecting controlled equipment.
7. Test GCIR3 transmission with a non-critical target.

No live Home Assistant deployment is performed by this repository build.

## Rollback

1. Remove or disable each Global Connect config entry.
2. Uninstall the repository from Marketplace/HACS, or remove `custom_components/global_connect` after preserving any desired logs.
3. Restart Home Assistant if requested.

Removing the integration does not change module network, serial, IR-mode, or sensor-notification configuration. Relay states are not persistent across a module reset or power cycle, but removing the integration itself does not reset them.

## Protocol reference

See [global-connect-unified-tcp-api.md](global-connect-unified-tcp-api.md) for the filtered Global Connect-only API specification and documented source deviations.

## License

This project is licensed under the [MIT License](LICENSE).

