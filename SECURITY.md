# Security policy

## Reporting

Use the repository's private vulnerability reporting facility if enabled.
If unavailable, contact the maintainer through their explicitly published
contact channel and request a private disclosure path. Do not put exploit
details, credentials, raw private data, or real facility information in a
public issue. Include the affected version, component, reproducible minimal
case and expected behavior without sharing personal information.

## Deployment boundaries

The local workbench, API and MCP tools are intended for research on a trusted
host. Use loopback binding by default. Before broader deployment, provide
authentication, TLS, rate and request-size limits, restricted egress, and
separate writable cache and publication directories. Do not expose a raw
MCP HTTP server to untrusted clients. No secret is needed for bundled reference
research. Optional keys are operator-managed; never commit them or publish
them in logs, sources, settings, web assets or release archives.

Treat retrieved records and model-produced text as untrusted input. Require
validated schemas and allowed source URLs, bounded sizes and explicit
data-source scope. Missing or unverified evidence must not be interpreted as
true or replaced by invented observations. External model integrations should
only receive deliberately authorized research content.
