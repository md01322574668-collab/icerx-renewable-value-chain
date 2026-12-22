"""Offline data grounding and official MCP client protocol tests."""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest

from icerx_renewable.agents.analyst import verify_brief
from icerx_renewable.agents.auditor import audit
from icerx_renewable.agents.runtime import model_brief
from icerx_renewable.agents.workflow import research

KW = dict(
    region="US",
    year=2025,
    metric="solar.generation_twh",
    value=Decimal("295.671383"),
    unit="TWh",
    scope="utility-scale",
)


@pytest.mark.parametrize(
    ("kwargs", "verdict"),
    [
        ({}, "VERIFIED"),
        ({"value": "296"}, "VERIFIED"),
        ({"value": "295671.383", "unit": "GWh"}, "VERIFIED"),
        ({"value": "295.671383", "unit": "GW"}, "MISLEADING_UNIT"),
        ({"year": 2024}, "CONTRADICTED"),
        ({"year": 2026}, "UNVERIFIABLE"),
        ({"scope": "all-sectors"}, "UNVERIFIABLE"),
        ({"scope": None}, "PARTIALLY_TRUE"),
        ({"scope": None, "value": "20"}, "UNVERIFIABLE"),
        ({"value": "NaN"}, "UNVERIFIABLE"),
        ({"value": True}, "UNVERIFIABLE"),
        ({"region": "ZZ"}, "UNVERIFIABLE"),
    ],
)
def test_structured_claim(kwargs: dict[str, Any], verdict: str) -> None:
    result = audit(**(KW | kwargs))
    assert result["verdict"] == verdict, result
    assert ElementTree.fromstring(result["svg"]).tag == "{http://www.w3.org/2000/svg}svg"


def test_wrong_year_evidence_is_same_reference() -> None:
    result = audit(**(KW | {"year": 2024}))
    assert result["actual"]["year"] == 2024
    assert Decimal(result["actual"]["value"]) == Decimal("219.833913")
    assert 2025 in result["possible_matching_years"]
    assert result["evidence"]["sources"]
    assert result["comparison"]["tolerance"] == "1.099169565"


@pytest.mark.parametrize(
    ("text", "verdict"),
    [
        ("In 2025 US utility-scale solar generation was 296 TWh.", "VERIFIED"),
        ("2025年美国公用事业级光伏发电量为296TWh。", "VERIFIED"),
        ("In 2025 US solar generation was 296 TWh.", "PARTIALLY_TRUE"),
        ("In 2025 US utility-scale solar generation was 296 GW.", "MISLEADING_UNIT"),
        ("In 2025 US utility-scale solar capacity was 153 GW.", "PARTIALLY_TRUE"),
        ("In 2025 US utility-scale net summer solar capacity was 153.35 GW.", "VERIFIED"),
        ("In 2025 US solar generation was not 296 TWh.", "UNVERIFIABLE"),
        ("In 2025 US solar generation was 296 TWh and wind 464 TWh.", "UNVERIFIABLE"),
        ("Solar generation was 296 TWh.", "UNVERIFIABLE"),
        ("In 2025 US all-sector rooftop solar generation was 296 TWh.", "UNVERIFIABLE"),
    ],
)
def test_text_claim(text: str, verdict: str) -> None:
    result = audit(text)
    assert result["verdict"] == verdict, result


def test_no_raw_untrusted_markup_in_card() -> None:
    raw = "In 2025 US utility-scale solar generation was 296 TWh. <script>alert(1)</script>"
    r = audit(raw)
    assert "<script>" not in r["svg"]
    assert "<script>" not in r["markdown"]
    assert audit(raw, **KW)["verdict"] == "UNVERIFIABLE"


def test_deterministic_roles_citations() -> None:
    result = research("US solar and wind generation in 2024 and 2025")
    assert result["mode"] == "deterministic"
    assert result["plan"]["years"] == [2024, 2025]
    assert [x["role"] for x in result["stages"]] == ["planner", "analyst", "modeler", "auditor"]
    verify_brief({"claims": result["claims"]}, result["evidence"])
    assert {x["year"] for x in result["evidence"]} == {2024, 2025}
    assert research("US solar generation in 2026")["unavailable_years"] == [2026]
    assert not research("US solar generation in 2026")["claims"]
    assert research("US versus China generation")["plan"]["regions"] == ["US", "CN"]


def test_scenario_hypothetical_evidence() -> None:
    result = research("US hypothetical datacenter simulation with wind and solar for 2025")
    assert result["scenario"]["kind"] == "scenario"
    modes = {x["mode"] for x in result["evidence"]}
    assert modes == {"observed_reference", "ASSUMPTION / NOT OBSERVED"}
    verify_brief({"claims": result["claims"]}, result["evidence"])


def test_postcheck_rejects_bad_numbers_and_citations() -> None:
    evidence = [
        dict(
            source_id="E1",
            value="12.5",
            unit="GW",
            metric="wind.net_summer_capacity_gw",
            year=2025,
            mode="observed_reference",
        )
    ]
    for item in (
        {"source_id": "E2", "value": "12.5", "unit": "GW"},
        {"source_id": "E1", "value": "100", "unit": "GW"},
        {"source_id": "E1", "value": "12.5", "unit": "TWh"},
    ):
        with pytest.raises(ValueError, match="post-check"):
            verify_brief({"claims": [item]}, evidence)


def test_optional_model_valid_and_rejected_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYDANTIC_AI_NO_VERSION_CHECK", "1")
    monkeypatch.setenv("PYDANTIC_AI_NO_BANNER", "1")
    pytest.importorskip("pydantic_ai")
    from pydantic_ai.messages import ModelResponse, ToolCallPart
    from pydantic_ai.models.function import FunctionModel
    from pydantic_ai.models.test import TestModel

    evidence = [
        dict(
            source_id="E1",
            value="12.5",
            unit="GW",
            metric="wind.net_summer_capacity_gw",
            year=2025,
            mode="observed_reference",
        )
    ]
    correct = {"source_id": "E1", "value": "12.5", "unit": "GW"}
    result = model_brief(evidence, model=TestModel(custom_output_args={"claims": [correct]}))
    assert result.claims[0].value == "12.5"

    def bad(_messages: Any, info: Any) -> Any:
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, {"claims": [correct | {"value": "800"}]})]
        )

    with pytest.raises(ValueError, match="post-check"):
        model_brief(evidence, model=FunctionModel(bad))
    monkeypatch.delenv("ICERX_RENEWABLE_AGENT_MODEL", raising=False)
    monkeypatch.delenv("ICERX_RENEWABLE_AGENT_API_KEY", raising=False)
    with pytest.raises(ValueError, match="explicit operator"):
        model_brief(evidence)


def _mcp_available() -> None:
    pytest.importorskip("mcp.server.mcpserver")


def test_mcp_official_stdio_client() -> None:
    _mcp_available()
    from mcp import Client, ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def perform() -> None:
        env = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join(
                [str(Path(__file__).resolve().parents[1] / "src"), os.environ.get("PYTHONPATH", "")]
            ),
        }
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "icerx_renewable.mcp_server.server"], env=env
        )
        # Explicit modern discovery and one actual source/claim call.
        async with Client(params, mode="2026-07-28") as session:
            assert session.protocol_version == "2026-07-28"
            assert len((await session.list_tools()).tools) == 7
            assert len((await session.list_resources()).resources) == 3
            assert len((await session.list_prompts()).prompts) == 2
            result = await session.call_tool(
                "get_value_chain_observations", {"region": "US", "from_year": 2025, "to_year": 2025}
            )
            assert not result.is_error, result
            assert result.structured_content["data"]["observations"][0]["year"] == 2025
            names = {item.name for item in (await session.list_tools()).tools}
            assert {"run_sensitivity_analysis", "simulate_hourly_grid_dispatch"} <= names
            result = await session.call_tool("run_sensitivity_analysis", {"trials": 10, "seed": 2})
            assert not result.is_error and result.structured_content["data"]["trials"] == 10
            claim = await session.call_tool(
                "audit_energy_claim", {"claim_text": "2025 US utility-scale solar generation was 296 TWh"}
            )
            assert not claim.is_error and claim.structured_content["verdict"] == "VERIFIED", claim
            assert ">Claim</text>" in claim.structured_content["svg"]
            assert ">Reference</text>" in claim.structured_content["svg"]
            compared = await session.call_tool(
                "compare_renewable_buildout",
                {"region": "CN", "from_year": 2020, "to_year": 2025, "compare_region": "DE"},
            )
            assert (
                not compared.is_error
                and compared.structured_content["data"]["comparison_type"] == "cross-region"
            )
        # The old ClientSession class intentionally uses the legacy handshake.
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as old:
                assert (await old.initialize()).protocol_version == "2025-11-25"
                assert len((await old.list_tools()).tools) == 7

    asyncio.run(perform())


def test_mcp_streamable_http_official_client_and_lifespan() -> None:
    _mcp_available()
    import httpx2
    from fastapi import FastAPI
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    from icerx_renewable.mcp_server.server import mount_http

    marks = []

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        marks.append("entered")
        yield
        marks.append("exited")

    app = FastAPI(lifespan=lifespan)
    mount_http(app)

    async def perform() -> None:
        async with app.router.lifespan_context(app):
            assert marks == ["entered"]
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as client:
                transport = streamable_http_client("http://127.0.0.1:8000/mcp", http_client=client)
                async with Client(transport, mode="2026-07-28") as session:
                    assert session.protocol_version == "2026-07-28"
                    tools = (await session.list_tools()).tools
                    assert len(tools) == 7
                    called = await session.call_tool("simulate_ai_datacenter_supply", {"load_mw": 500.0})
                    assert not called.is_error and called.structured_content["kind"] == "scenario", called
                    observations, comparison, audited = await asyncio.gather(
                        session.call_tool(
                            "get_value_chain_observations",
                            {"region": "US", "from_year": 2025, "to_year": 2025},
                        ),
                        session.call_tool(
                            "compare_renewable_buildout",
                            {"region": "CN", "from_year": 2020, "to_year": 2025, "compare_region": "DE"},
                        ),
                        session.call_tool(
                            "audit_energy_claim",
                            {"claim_text": "2025 US utility-scale solar generation was 296 TWh"},
                        ),
                    )
                    assert (
                        not observations.is_error
                        and observations.structured_content["data"]["from_year"] == 2025
                    )
                    assert (
                        not comparison.is_error
                        and comparison.structured_content["data"]["comparison_type"] == "cross-region"
                    )
                    assert not audited.is_error and audited.structured_content["verdict"] == "VERIFIED"
        assert marks == ["entered", "exited"]

    asyncio.run(perform())


def test_ember_structured_claim_uses_reported_capacity() -> None:
    from icerx_renewable.services.observatory import value_chain

    doc = value_chain(region="CN", from_year=2025, to_year=2025, source="reference")
    row = doc["data"]["observations"][0]
    value = row["solar"]["capacity_gw"]
    result = audit(
        region="CN", year=2025, metric="solar.capacity_gw", value=value, unit="GW", scope="all-sectors"
    )
    assert result["verdict"] == "VERIFIED", result
    assert result["actual"]["scope"] == "all-sectors"
    assert result["evidence"]["sources"] == doc["sources"]
    assert (
        audit(
            region="CN",
            year=2025,
            metric="solar.net_summer_capacity_gw",
            value=value,
            unit="GW",
            scope="all-sectors",
        )["verdict"]
        == "UNVERIFIABLE"
    )
