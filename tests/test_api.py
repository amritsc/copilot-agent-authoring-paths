"""Hold the REST facade to the OpenAPI document the API plugin ships."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from jsonschema import Draft4Validator

from pricing_api.app import create_app

ROOT = Path(__file__).resolve().parents[1]
SPEC = yaml.safe_load((ROOT / "agents/rest-plugin/appPackage/apiSpecificationFile/openapi.yaml").read_text())


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(offline=True)) as c:
        yield c


def conforms(body, schema_name: str) -> None:
    # OpenAPI 3.0 schemas are close enough to draft 4 for these shapes; refs resolve against the spec.
    schema = {"$ref": f"#/components/schemas/{schema_name}", "components": SPEC["components"]}
    Draft4Validator(schema).validate(body)


def test_routes_match_the_openapi_document(client):
    implemented = {
        (path, method): op.get("operationId")
        for path, item in client.app.openapi()["paths"].items()
        for method, op in item.items()
    }
    documented = {
        (path, method): op["operationId"] for path, item in SPEC["paths"].items() for method, op in item.items()
    }
    assert implemented == documented


def test_compare_regions(client):
    response = client.get(
        "/compare-regions", params={"arm_sku_name": "Standard_D4s_v5", "regions": "westeurope, eastus,uksouth"}
    )
    assert response.status_code == 200
    body = response.json()
    conforms(body, "RegionComparison")
    assert body["results"][0]["region"] == "eastus"


def test_estimate(client):
    payload = {"pricing": "reservation_3y", "items": [{"arm_sku_name": "Standard_D2s_v5", "region": "eastus"}]}
    response = client.post("/estimate", json=payload)
    assert response.status_code == 200
    body = response.json()
    conforms(body, "Estimate")
    assert body["lines"][0]["basis"].startswith("reservation")


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("get", "/compare-regions", {"params": {"arm_sku_name": "Standard_D2s_v5", "regions": "eastus"}}),
        ("post", "/estimate", {"json": {"items": []}}),
        ("post", "/estimate", {"json": {"items": [{"arm_sku_name": "x y", "region": "eastus"}]}}),
    ],
)
def test_bad_input_is_400_with_a_message(client, method, path, kwargs):
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code == 400
    conforms(response.json(), "Error")
    assert response.json()["error"]
