# Contributing

## Development setup

Linux quality and validation checks run in GitHub Actions so contributors use the
same pinned Home Assistant environment. The workflow runs Ruff, strict mypy,
pytest with the Home Assistant test harness, 100% config-flow coverage, hassfest,
and the Marketplace/HACS validator. All jobs must pass before publishing a release.

## Release checklist

1. Update `CHANGELOG.md`.
2. Set the same semantic version in `pyproject.toml` and
   `custom_components/global_connect/manifest.json`.
3. Run the tests and repository validators.
4. Commit the release changes.
5. Create a GitHub release whose tag exactly matches the manifest version.
6. Install or update that release through Home Assistant Marketplace and test
   it with supported hardware.

Do not commit credentials, Home Assistant diagnostics, device addresses, or
captured IR data from private environments.
