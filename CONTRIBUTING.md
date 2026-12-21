# Contributing

1. Use Python 3.11+ in a virtual environment and run
   `python -m pip install -e '.[dev]'`.
2. Run `python -m pytest -m 'not live'` before filing a pull request.
   Unit and ASGI tests deliberately use invented fixture rows. They must
   remain deterministic and not depend on Internet connectivity or a
   developer's local cache.
3. Run `ICERX_LIVE_TEST=1 python -m pytest -m live` on a network-enabled
   machine when changing the upstream provider. CI has a manual live check.
4. When adding a data field, document its exact upstream series, period,
   unit, missing-data behavior, and limits in DATA.md. Never combine nameplate
   capacity, net summer capability, and actual generation as though they
   measure the same thing.
5. Do not commit API credentials, user cache files, scraped files, private
   notes, or downloaded CSVs. File bug reports with the command, version,
   source series and error message but omit personal paths or identifiers.

## Architecture

- `renewable_domain.py`: parsing, units, comparative calculations and typed models.
- `renewable_eia.py`: fixed public endpoint URLs and bounded downloads.
- `renewable_service.py`: selection, refresh policy, and versioned atomic
  last-known-good cache.
- `renewable_value_chain.py`: CLI and shared CSV formatter.
- `renewable_api.py`: FastAPI routes and accessible server-rendered dashboard.

Production instances should use a writable cache volume outside any public
web root, and use the platform's rate limits and HTTPS termination. No route
allows a caller to change a source URL or force-refresh EIA. The cache is
single-process synchronized; multi-worker deployments may independently
refresh and should use a single worker or a shared coordination layer if
upstream volume is a concern. The app has no accounts, admin endpoint, or
credentials. `/healthz` only reports process health; data routes return 503
when no acceptable source is available.

## Release checklist

- Run the offline suite before opening a PR. CI tests the declared Python
  versions on Linux plus Python 3.12 on Windows.
- Build the source distribution and wheel with `python -m build`.
  Install the wheel in a clean environment and run `renewable-value-chain --help`
  outside the checkout. CI checks this on Linux and Windows.
- When source handling changes, use the manual **Verify** workflow to check
  the live public source. Do not make pull-request checks depend on that service.
- Update CHANGELOG.md for user-visible changes. Keep data units and CLI/API
  compatibility within the current major version.
