# Renewable workbench

A React 19 / TypeScript / Vite light-first research UI. Native SVG charts
(instead of an additional chart runtime) show real source values and expose
data labels, tooltips and a keyboard-accessible year selection. EIA and Ember
remain separate editions, and source fingerprints refer to the raw input data.

## Development

From the project root:

```sh
npm --prefix web ci
npm --prefix web run build:wheel
npm --prefix web test
cd web
npx playwright-core install --with-deps chromium
npm run test:browser
```

The browser test requires Chromium; use `ICERX_CHROMIUM` to select an existing
executable. The build uses the two canonical source assets under `src/`;
do not duplicate or hand-edit their normalized content. `build:wheel` copies
`web/dist/` to `src/icerx_renewable/assets/web_dist/`. A standalone static
deployment can publish `web/dist/` directly under a path prefix.

The default and GitHub Pages modes use only bundled reference data and
browser-based deterministic calculations; they do not send requests to a
model or API. The Ember asset is loaded on demand. U.S. EIA uses utility-scale
scope, and Ember international comparisons use the same all-sector source
edition, including any U.S. Ember endpoint. Missing metrics are unavailable,
not zero. The browser's scenario equations use JavaScript numeric arithmetic;
the connected backend is the authoritative Decimal calculation. Both model
annual energy accounting, not hourly reliability.

The self-hosted FastAPI mount `/workbench/` is the only place the explicit
Connected selector is enabled. It requests the corresponding typed
`/api/v2/` endpoint. Errors remain errors rather than silently falling back
to frozen results. Offline claim checking is a structured deterministic form;
bounded text claims use the connected API, with no provider subscription implied.

Research views:
- observed pulse: EIA real observations, Ember historical context, provenance and
  observed generation mix;
- compare: same-source years or separate same-scope Ember country comparison,
  downloads with source fingerprint;
- scenario: annual assumptions with optional user-supplied cost and emissions
  inputs;
- claim auditor: dimension-normalized checks against exact-year reference
  observations, scope and evidence.

`scripts/capture-demo.mjs` captures a real browser screenshot and a sequence
of 15 screens from actual UI actions for the repository animation. The animation
is presentation media, not a live model recording.
