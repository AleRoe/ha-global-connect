# Contributing

## Development setup

Use Python 3.14 or newer. The protocol tests use only the Python standard
library:

```text
python -m unittest discover -s tests -v
```

The repository's GitHub Actions also run hassfest and the HACS integration
validator. Both checks must pass before publishing a release.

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
