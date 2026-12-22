# Contributing

Start with [AGENTS.md](AGENTS.md) and [DATA.md](DATA.md). Use Python 3.11+
and a clean environment:

```bash
uv sync --extra dev
uv run ruff check src tests scripts tools
uv run mypy src/icerx_renewable
uv run pytest -q -m 'not live'
npm --prefix web ci
npm --prefix web test
npm --prefix web run build:wheel
uv build
```

Core and CI tests should be deterministic without API keys or source network
access. Clearly label invented fixtures; never redistribute fixture numbers as
statistics. Browser tests must exercise actual user workflows, input limits,
navigable layouts and safe rendering of user text.

## New data adapter

Propose a small, bounded adapter with a specific source and schema contract.

- Record the exact dataset, publisher URL, date, license, coverage, dimensions,
  unit and source scope. Establish redistribution permission before committing
  any artifact.
- Use a declarative allowlist for HTTPS source hosts, validated redirect
  destinations, bounded transport and retry behavior.
- Validate every selected observation and join; reject malformed or duplicate
  fields and incompatible statistics. Preserve missing values and denominator
  definitions. Track source and bundled artifact digests separately.
- Keep explicit acquisition modes. Offline reads must not block on refresh,
  and a remote failure must not replace validated, newer records.
- Add fixture tests, source metadata and an opt-in live test. Avoid API
  credentials, user caches or private local paths in source control.

## Review and release

Build current browser assets before building the wheel/source distribution.
Install both from outside the source checkout. Check legacy v1 compatibility,
native MCP discovery and invocation, and the research workbench. Verify CI
for the precise commit. The staged workflow templates in `deploy/ci/` are
activated by a maintainer with workflow permissions. All public deployment
paths require the relevant gates; a validation-only dispatch is not a release.

Make user-visible changes in CHANGELOG.md. Public documentation should explain
current capabilities and boundaries, not describe every implementation step.
Version tags and release assets are immutable; create a new tag for new content. See [verification and release automation](docs/release.md) for the workflow contract.

## Contribution licensing
By submitting new contributions for inclusion, you license only material
you have the right to license under the project's [MITNC-1.0](LICENSE)
terms. Disclose third-party material and keep its required notices; do not
relicense upstream code or data without rights holder authorization.
This applies to new submissions, not previous contributions retroactively.
