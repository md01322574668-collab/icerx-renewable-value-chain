"""V4.1 review regression acceptance, deterministic and no external model keys."""

import builtins
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from icerx_renewable import __version__
from icerx_renewable.adapters.http_client import AsyncHTTPClient
from icerx_renewable.agents.analyst import verify_brief
from icerx_renewable.agents.runtime import _configured_model, async_model_brief
from icerx_renewable.agents.workflow import async_research
from icerx_renewable.api.app import create_app


def test_native_provider_does_not_import_openai(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def guarded(name: str, *args: Any, **kwargs: Any) -> Any:
        if (
            name == "openai"
            or name.startswith("pydantic_ai.models.openai")
            or name.startswith("pydantic_ai.providers.openai")
        ):
            raise ImportError("test only: OpenAI SDK is not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded)
    monkeypatch.setenv("ICERX_MODEL", "google-gla:gemini-2.5-flash")
    assert _configured_model() == "google-gla:gemini-2.5-flash"


def evidence() -> list[dict[str, Any]]:
    return [
        dict(
            source_id="E1",
            value="1098.4025",
            unit="TWh",
            year=2025,
            region="CN",
            metric="solar.generation_twh",
            mode="observed_reference",
            scope="all-sectors",
        ),
        dict(
            source_id="E2",
            value="17.159842",
            unit="%",
            year=2024,
            region="DE",
            metric="solar.generation_share_pct",
            mode="observed_reference",
            scope="all-sectors",
        ),
    ]


@pytest.mark.parametrize(
    "sentence",
    [
        "China generated 1,098.40 TWh [E1].",
        "中国2025年光伏发电量为1,098.4 TWh [E1]。",
        "Germany share was 17.16 percent in 2024 [E2].",
        "China generated 1,098.40 TWh [E1]. Germany share was 17.16% [E2].",
    ],
)
def test_validated_display_rounding(sentence: str) -> None:
    ev = evidence()
    claims = [
        dict(source_id="E1", value=ev[0]["value"], unit="TWh"),
        dict(source_id="E2", value=ev[1]["value"], unit="%"),
    ]
    assert verify_brief(dict(claims=claims, narrative_summary=sentence), ev).narrative_summary == sentence


@pytest.mark.parametrize(
    "sentence",
    [
        "China generated 1,098.99 TWh [E1].",
        "China generated 10,98.4 TWh [E1].",
        "China generated 1,098.40 GW [E1].",
        "Germany generated 1,098.40 TWh [E1].",
        "China wind generation was 1,098.40 TWh [E1].",
        "China generated 1,098.40 TWh in 2024 [E1].",
        "China generated 1,098.40 TWh. [E1]",
        "Germany share was 18 percent [E2].",
        "China generated 1098.4025 TWh [E2].",
        "China generated 1,098.40 TWhfoo [E1].",
        "China generated 2025 TWh [E1].",
    ],
)
def test_refuses_unbound_or_fabricated_quantities(sentence: str) -> None:
    ev = evidence()
    claim = dict(source_id="E1", value=ev[0]["value"], unit="TWh")
    with pytest.raises(ValueError):
        verify_brief(dict(claims=[claim], narrative_summary=sentence), ev)


@pytest.mark.asyncio
async def test_async_mode_no_nested_loop() -> None:
    pytest.importorskip("pydantic_ai")
    from pydantic_ai.models.test import TestModel

    ev = evidence()
    model = TestModel(
        custom_output_args={
            "claims": [dict(source_id="E1", value=ev[0]["value"], unit="TWh")],
            "narrative_summary": "China generated 1,098.40 TWh [E1].",
        }
    )
    assert (await async_model_brief(ev, model=model)).narrative_summary
    result = await async_research("Global 2025 wind and solar generation share and emissions intensity")
    assert any(x["metric"] == "emissions_intensity_gco2e_per_kwh" for x in result["evidence"])


def test_sensitivity_alias_hidden_and_version() -> None:
    with TestClient(create_app()) as client:
        spec = client.get("/openapi.json").json()
        assert spec["info"]["version"] == __version__
        assert "/api/v2/sensitivity" not in spec["paths"]
        assert "/api/v2/simulate/sensitivity" in spec["paths"]
        assert (
            client.post("/api/v2/sensitivity", json={"trials": 10}).json()
            == client.post("/api/v2/simulate/sensitivity", json={"trials": 10}).json()
        )


@pytest.mark.asyncio
async def test_transport_user_agent_matches_package_version() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["User-Agent"] == f"icerx-renewables-research/{__version__}"
        return httpx.Response(200, content=b"data")

    client = AsyncHTTPClient(allowed_hosts={"www.eia.gov"}, transport=httpx.MockTransport(handler))
    assert (await client.fetch("https://www.eia.gov/reference")).payload == b"data"
