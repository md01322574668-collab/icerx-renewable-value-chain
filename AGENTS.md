# Repository guardrails

## Scope and integrity

- Maintain the public renewable research project only. Do not use private databases, accounts, source files or credentials.
- Keep observed data, compatible comparisons, and hypothetical scenarios separate. Every measured field must retain source identity, scope, date and unit; missing means unavailable, never zero by inference.
- Distinguish GW (power) from GWh/TWh (energy), annual generation from nameplate/net summer capacity, and assumed capacity factors from observed utilization.
- Default research, audits, reference CLI and demonstration must operate without credentials or upstream traffic after installation. External LLMs, live sources and optional solvers are explicit choices.
- Do not add data without verifying source schema and redistribution terms. Record SHA-256 of retrieved source bytes; separately validate normalized artifact integrity. Do not include raw upstream files if redistribution is unverified.
- Do not weaken TLS/redirect validation or run network access under a shared read lock. Bound responses, retries, inputs, assumptions and tool outputs. Never accept arbitrary URLs or arbitrary SQL from public API/MCP inputs.
- Do not let generated text invent observations. Keep evidence and scenario labels attached. Do not claim mathematically guaranteed factual accuracy or actual operational performance.
- Preserve existing v1 routes and three legacy console commands; add v2 behavior using typed contracts and a package-local asset bundle. Maintain explicit compatibility tests.
- Keep public product README and usage docs current; archive implementation/review history separately in CHANGELOG.md or docs/reviews. Avoid duplicating instructions and exposing internal activity or secrets.

## Project gates

Run the following in the repository checkout and report failures explicitly:

```bash
uv sync --extra dev
uv run ruff check src tests scripts tools
uv run ruff format --check src tests scripts tools
uv run mypy src
uv run pytest -q -m 'not live'
npm --prefix web ci
npm --prefix web test
npm --prefix web run build:wheel
uv build
```

Build the web assets before producing distributions. Test the installed wheel from a different directory, exercise actual CLI/API/MCP tools (without external keys), verify the static browser entry point, and smoke-test Compose where Docker is available. Run live-source checks only on explicit request or the separate data pulse workflow.

Do not use git force-push, publish unverified artifacts, replace immutable version tags, enable paid resources, or expand permissions. A validated local build does not demonstrate a hosted deployment.
