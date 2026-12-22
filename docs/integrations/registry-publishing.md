# MCP discovery and publication

The root [server.json](../../server.json) is a schema-valid **manual-installation** manifest using the official `2025-12-11` schema. It intentionally has no public remote endpoint and no unverified package entry. The project exposes seven read-only tools over stdio and, when explicitly enabled, local Streamable HTTP.

- [Official registry requirements](https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/server-json/official-registry-requirements.md)
- [Official publishing guide](https://modelcontextprotocol.io/registry/quickstart)
- [Package ownership verification](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/package-types.mdx)

A real PyPI listing needs an owner-configured pending trusted publisher: GitHub owner `md01322574668-collab`, repository `icerx-renewable-value-chain`, workflow `release.yml`, environment `pypi`. The existing release workflow publishes only when `PUBLISH_PYPI=true` and the GitHub Release/artifacts are verified. Never enable this variable until the trusted publisher and package ownership are verified. The README contains the exact MCP ownership marker.

After the PyPI release is publicly visible and its artifact matches the verified GitHub Release, test the following in a clean environment:

```sh
uvx --from 'renewable-value-chain[mcp]==4.1.1' icerx-renewable mcp --transport stdio
```

This is a **conditional future command**, not a claim of current PyPI availability. Until then, use the published Git-tag installation instructions in the README. Because the legacy `renewable-value-chain` executable must remain backward compatible, do not advertise a registry-generated command that starts the wrong executable or omits the MCP extra. Keep the manual-installation registry manifest until a registry client can reproduce the exact tested command. Do not claim that the Pages demo is a remotely hosted MCP endpoint.

The verified package and GitHub namespace ownership are distinct. The manual-installation manifest can be submitted after GitHub namespace authentication, with the exact release version; submission and approval are not inferred from a valid schema. Smithery and Glama are separate directories with their own account and eligibility requirements.
