<!-- mcp-name: io.github.md01322574668-collab/icerx-renewable-value-chain -->
<div align="center">

# icerx · Renewable Value Chain

**Evidence-first renewable energy value-chain research, wind/solar/storage scenarios, and multilingual claim auditing. 新能源产业链与可再生能源研究，支持风光储情景及多语种证据核查。**

[![Verify](https://github.com/md01322574668-collab/icerx-renewable-value-chain/actions/workflows/ci.yml/badge.svg)](https://github.com/md01322574668-collab/icerx-renewable-value-chain/actions/workflows/ci.yml) [![Release](https://img.shields.io/github/v/release/md01322574668-collab/icerx-renewable-value-chain)](https://github.com/md01322574668-collab/icerx-renewable-value-chain/releases) [![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE) [![Python](https://img.shields.io/badge/Python-3.11%2B-blue)](pyproject.toml)

[Research workbench](https://md01322574668-collab.github.io/icerx-renewable-value-chain/) · [Usage](docs/usage.md) · [Data methods](DATA.md) · [中文](#中文)

</div>

Compare renewable electricity generation, capacity and their historical changes using dated public-data references. Explore a transparent annual-energy wind/solar/storage scenario, then audit quantitative energy claims against compatible evidence. Each calculation keeps units, geographic boundaries, assumptions and source provenance visible. The research desk supports deterministic analysis and an explicitly configured model-assisted mode with numeric citation checks.

![15-second browser walkthrough: claim unit check, verified claim, EIA annual observations, Ember comparison, AI/BESS scenario, and research desk](docs/assets/workbench-v4.webp)

[View a still screenshot](docs/assets/workbench-v4.png).

## Explore in 30 seconds

- [Open the bilingual workbench](https://md01322574668-collab.github.io/icerx-renewable-value-chain/) for the dated references and an example research brief.
- Compare EIA and Ember only where their statistical boundaries match; every cited record includes source metadata and SHA-256.
- Use the structured auditor for quantitative claims and the optional synthetic single-bus solver for representative-day scenarios.

| Question | Research evidence |
|---|---|
| How did Chinese, American and German solar generation change? | Same-edition Ember records by area and year; explicit scope and source fingerprint. |
| What annual clean energy corresponds to a continuous 500 MW load? | 4.38 TWh in a 365-day year; storage losses and capacity factors remain operator assumptions. |
| Does a reported GW figure measure electricity generation? | An explicit dimensional check before any numeric comparison. |

## Start locally

```bash
git clone https://github.com/md01322574668-collab/icerx-renewable-value-chain.git
cd icerx-renewable-value-chain
python -m pip install .
icerx-renewable data --region US
icerx-renewable simulate --load-mw 500
icerx-renewable serve
```

Open `http://127.0.0.1:8000/workbench/`. The dated reference is available offline after installation and requires neither an account nor an API key. Explicit live mode may require network access; optional model integrations require your own configuration.

## Example: 500 MW continuous demand

Under the published default assumptions (365 days, 80% annual clean-energy target, 60:40 solar/wind split, capacity factors 24%/36%, 85% round-trip storage efficiency), the model yields about 1,044.118 MW solar, 464.052 MW wind, and 400 MW / 1,600 MWh storage. The annual target is **not** hourly coverage, firm supply, or a site-specific forecast. The self-hosted optional grid extra can solve a separate synthetic representative day.

[See three reproducible audit cards](docs/examples.md) · [Methods and limitations](DATA.md)

## Research workflow

Two dated reference scopes support U.S. EIA annual utility-scale research and selected Ember country/economy plus World aggregates. Representative ATB planning benchmarks retain their distinct model-based scope; EIA national planned additions and retirements are labeled as plans, not realized output.

| Surface | Purpose |
|---|---|
| Value-chain workbench | Review comparable observed capacity (GW), net electricity generation (TWh) and generation share (%) with dated provenance. |
| Comparison | Contrast compatible years or supported countries without combining different statistical scopes. |
| Scenario laboratory | Explore hypothetical clean-energy targets, wind/solar capacity assumptions, storage duration, losses and optional financial inputs. |
| Claim auditor | Match structured or supported multilingual energy claims to a compatible observation, flag unit errors and return traceable evidence or an explicit unavailable result. |
| Research and MCP | Use bounded tool-based research and seven native Model Context Protocol tools (official Python SDK 2.x) in compatible clients. |
| Optional analytics | Query validated observations with DuckDB or run an explicitly synthetic representative-period PyPSA experiment. |

```text
Public source / dated reference
          ↓
Validated adapter + source fingerprint
          ↓
Observation & comparison | Scenario (assumptions)
          ↓
Claim auditor / research tools
          ↓
CLI · API · MCP · Workbench
```

### Model Context Protocol

Install the optional MCP dependency into the same Python environment:

```bash
python -m pip install '.[mcp]'
icerx-renewable mcp --transport stdio
```

For a non-PyPI checkout, install or invoke a verified release tag directly from its repository:

```bash
uvx --from 'renewable-value-chain[mcp] @ git+https://github.com/md01322574668-collab/icerx-renewable-value-chain.git@v4.1.1' icerx-renewable mcp --transport stdio
```

[Lightweight MCP client configuration](docs/integrations/mcp-client.json) loads the core MCP server. [Full configuration](docs/integrations/mcp-client-full.json) adds optional grid, analytics and model dependencies. For an already installed local package, use this configuration:

```json
{
  "mcpServers": {
    "icerx-renewable": {
      "command": "icerx-renewable",
      "args": ["mcp", "--transport", "stdio"]
    }
  }
}
```

The default research and calculation tools use deterministic records and assumptions; a PydanticAI model-assisted evidence-selection mode is optional and separately configured. Refer to [usage](docs/usage.md) for local HTTP serving, claim inputs and the API contract.

[Three reproducible evidence-card examples](docs/examples.md) illustrate supported and contradicted quantitative claims.

[Registry and distribution notes](docs/integrations/registry-publishing.md) distinguish the local server, published Git tags, and external listings.

## Evidence boundaries

- Observations are dated source records, not real-time monitoring; provenance hashes identify source bytes rather than prove every underlying statement.
- Capacity is power, generation is energy. Net summer capability is not the same as nameplate capacity or annual average availability.
- Missing measurements remain missing. A scenario is not observed history, an operational power-flow study, a reliability guarantee or investment advice.
- Project-owned code uses MITNC-1.0; data retain their own source terms, as described in [DATA.md](DATA.md). Browser dependency licenses and notices are included in [web/public/licenses](web/public/licenses).

---

## 中文

**icerx 新能源产业链与可再生能源研究台**将可追溯的公开能源数据、确定性情景模型和结构化声明核查组织为同一研究工作流。项目区分装机功率（GW）、实际发电量（TWh）、发电量占比以及假设情景。

- **观测与对比**：按国家、年份及数据口径读取参考资料、比较指标并查看来源。
- **风光储情景沙盒**：输入假设负荷、绿电目标、容量因子及储能参数，估算年度能量需求与容量配置，不将结果解释为实际调度。
- **多国声明核查**：支持中英文明确声明、范围比较与增长率，检查指标、数值、单位、年份与口径，并根据来源提供可复核的判断或明确标注无法核实。
- **研究工具与 MCP**：支持最多四个地区的同源研究、敏感性分析及抽象 24 小时储能调度，为 CLI、API 和兼容模型客户端提供结构化入口。模型能力按需配置，核心确定性算法可离线运行。

```bash
python -m pip install .
icerx-renewable data --region US
icerx-renewable simulate --load-mw 500
icerx-renewable serve
```

本地访问：`http://127.0.0.1:8000/workbench/`。

更多参数见 [使用文档](docs/usage.md)，统计口径与许可证见 [数据文档](DATA.md)。旧版 CLI 和 API v1 入口继续保留。可选完整能力安装：`python -m pip install ".[all]"`。

## License

Project-owned source and documentation distributed from this branch are
licensed under [MIT + No Claude (MITNC-1.0)](LICENSE)
(`LicenseRef-MITNC-1.0`), effective 2026-12-22. The
[official upstream text](https://github.com/the-shop/mitnc/blob/c60939f0d38bcd3368c16680de33d2cf96adb87a/LICENSE) is used unchanged except
for the existing copyright holder. This is a **source-available** license,
not an OSI-approved open-source license.

Previously distributed MIT-licensed versions retain their original terms and
rights; this change does not revoke those grants or alter old tags or release
artifacts. Third-party code, dependency notices, external data and their
applicable licenses or terms remain unchanged. See [DATA.md](DATA.md).
Independent users' choice of tools is governed by Section 2(c) of the
license; this is not a blanket prohibition on independent tool use.

### 中文许可说明

本分支自 2026-12-22 起采用 [MITNC-1.0](LICENSE)，属于源码可见协议而非 OSI 开源许可证。历史 MIT 版本、第三方依赖及数据保留原许可。
