<div align="center">

# icerx · Renewable Value Chain

**Evidence-first renewable energy research, scenario analysis and claim auditing.**

[![Verify](https://github.com/md01322574668-collab/icerx-renewable-value-chain/actions/workflows/ci.yml/badge.svg)](https://github.com/md01322574668-collab/icerx-renewable-value-chain/actions/workflows/ci.yml) [![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE) [![Python](https://img.shields.io/badge/Python-3.11%2B-blue)](pyproject.toml)

[Research workbench](https://md01322574668-collab.github.io/icerx-renewable-value-chain/) · [Usage](docs/usage.md) · [Data methods](DATA.md) · [中文](#中文)

</div>

Compare renewable electricity generation, capacity and their historical changes using dated public-data references. Explore a transparent annual-energy wind/solar/storage scenario, then audit quantitative energy claims against compatible evidence. Each calculation keeps units, geographic boundaries, assumptions and source provenance visible.

![15-second browser walkthrough: claim unit check, verified claim, EIA annual observations, Ember comparison, and AI/BESS scenario](docs/assets/workbench-v3.webp)

[View a still screenshot](docs/assets/workbench-v3.png).

## Start locally

```bash
git clone https://github.com/md01322574668-collab/icerx-renewable-value-chain.git
cd icerx-renewable-value-chain
python -m pip install .
icerx-renewable data --region US
icerx-renewable simulate --load-mw 500
icerx-renewable serve
```

Open **http://127.0.0.1:8000/workbench/**. The dated reference is available offline after installation and requires neither an account nor an API key. Explicit live mode may require network access; optional model integrations require your own configuration.

## Research workflow

Two dated reference scopes support U.S. EIA annual utility-scale research and selected Ember country/economy plus World aggregates. Representative ATB planning benchmarks retain their distinct model-based scope; EIA national planned additions and retirements are labeled as plans, not realized output.

| Surface | Purpose |
|---|---|
| Value-chain workbench | Review comparable observed capacity (GW), net electricity generation (TWh) and generation share (%) with dated provenance. |
| Comparison | Contrast compatible years or supported countries without combining different statistical scopes. |
| Scenario laboratory | Explore hypothetical clean-energy targets, wind/solar capacity assumptions, storage duration, losses and optional financial inputs. |
| Claim auditor | Match structured energy claims to a compatible observation, flag unit errors and return traceable evidence or an explicit unavailable result. |
| Research and MCP | Use bounded tool-based research and native Model Context Protocol tools (official Python SDK 2.x) in compatible clients. |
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

Example client configuration (replace the executable with its absolute path when needed):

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

## Evidence boundaries

- Observations are dated source records, not real-time monitoring; provenance hashes identify source bytes rather than prove every underlying statement.
- Capacity is power, generation is energy. Net summer capability is not the same as nameplate capacity or annual average availability.
- Missing measurements remain missing. A scenario is not observed history, an operational power-flow study, a reliability guarantee or investment advice.
- The code is MIT-licensed; data retain their own source terms, as described in [DATA.md](DATA.md).

---

## 中文

**icerx 新能源价值链研究台**将可追溯的公开能源数据、确定性情景模型和结构化声明核查组织为同一研究工作流。项目区分装机功率（GW）、实际发电量（TWh）、发电量占比以及假设情景。

- **观测与对比**：按国家、年份及数据口径读取参考资料、比较指标并查看来源。
- **风光储情景沙盒**：输入假设负荷、绿电目标、容量因子及储能参数，估算年度能量需求与容量配置，不将结果解释为实际调度。
- **声明核查**：检查指标、数值、单位、年份与口径，并根据来源提供可复核的判断或明确标注无法核实。
- **研究工具与 MCP**：为 CLI、API 和兼容模型客户端提供结构化入口。模型能力按需配置，核心确定性算法可离线运行。

```bash
python -m pip install .
icerx-renewable data --region US
icerx-renewable simulate --load-mw 500
icerx-renewable serve
```

本地访问 **http://127.0.0.1:8000/workbench/**；更多参数见[使用文档](docs/usage.md)，统计口径与许可证见[数据文档](DATA.md)。旧版 CLI 和 API v1 入口继续保留。
