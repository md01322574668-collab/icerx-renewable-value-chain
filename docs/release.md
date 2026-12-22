# Verification and release automation

The canonical workflow definitions live only in `.github/workflows/`. Their scopes are
separate: verification is read-only, Pages publication grants only Pages and
identity-token permissions, weekly data pulse grants read-only contents access by default (explicit manual draft review uses a separate scoped job),
and stable release publication grants contents write only at its final job.

## Release criteria

1. Working tree and current version match the intended stable tag and
   CHANGELOG.md notes. Do not change an existing tag or release.
2. `Verify` checks Python targets, offline validation and installed package
   behavior, frontend tests and Chromium, optional integrations, and Compose.
   The data source live check is manual, outside the offline verification
   matrix. A failed gate prevents tag-driven publication.
3. A release workflow triggered by an exact stable Git tag checks that the
   commit belongs to main and the remote tag still points to that commit.
   Manual workflow dispatch is validation-only.
4. Build a single wheel and sdist set. Check exact package/version metadata,
   archive member names and required data/web assets, verify the checksum
   manifest, then install and smoke-test the exact wheel. The artifact transfer
   is checked again by the publication job.
5. The publication job creates the matching GitHub Release on the verified
   existing tag and verifies the final asset set. No overwrites.
6. PyPI trusted publishing remains disabled unless the maintainer has set up
   the exact project/workflow/environment on PyPI and deliberately opted in
   through repository variable `PUBLISH_PYPI=true`. A GitHub Release is not
   evidence of a PyPI listing.

## Local reviewer reproduction

```bash
uv sync --locked --extra dev
npm --prefix web ci
npm --prefix web run build:wheel
uv run --no-sync pytest -q -m 'not live'
uv build --no-sources --out-dir dist/release-test
rm -f dist/release-test/.gitignore
python scripts/release_checks.py seal --tag v4.1.0 --directory dist/release-test
python scripts/release_checks.py verify --tag v4.1.0 --directory dist/release-test
```

Use the current project version rather than the example tag when reviewing
a later release. Prepare artifacts in a fresh directory, without copying
unrelated build output or local data into it.

## Scheduled data checks

The weekly pulse produces a validation report only. It checks the source
schema, fingerprints and coverage against pinned observations. It does not
automatically publish normalized replacements, open a pull request, or merge
source revisions. A maintainer independently checks applicable redistribution
terms and reviewable changes before preparing a new reference edition. Regenerate
and test both server and static browser assets as a single reviewed update.


The optional manual `create_draft` input can propose normalized changes on a unique draft branch after all providers pass validation and only if observations changed. The maintainer reviews data rights, source scope and regenerated browser assets before merging. Scheduled checks never create a PR. Repository Actions must already permit draft PR creation; do not expand repository policy merely to enable this option.
