"""API contract: the four calls return the documented shapes (service methods and HTTP routes)."""
import pytest
from fastapi.testclient import TestClient

from src.api.service import Service, create_app


@pytest.fixture(scope="module")
def svc(quick_run):
    return Service(outputs=str(quick_run[0]))


def test_predict_tabular(svc):
    r = svc.predict_tabular("33127")
    assert 0 <= r["p_fast_ensemble"] <= 1 and r["label"] in {"fast", "slow"}
    assert isinstance(r["needs_human_review"], bool)


def test_recommend_excludes_already_saved(svc):
    r = svc.recommend("B0001", k=5)
    assert len(r["recommended"]) == 5
    assert not {x["zip"] for x in r["recommended"]} & set(r["saved"])


def test_forecast_has_horizon_and_ordered_interval(svc):
    r = svc.forecast("33127")
    assert len(r["forecast"]) == 3
    assert all(f["low_80"] <= f["days"] <= f["high_80"] for f in r["forecast"])


def test_policy_is_a_5x5_grid(svc):
    p = svc.policy()["policy"]
    assert len(p) == 5 and all(len(r) == 5 for r in p)


def test_http_routes(quick_run):
    client = TestClient(create_app(str(quick_run[0])))
    assert client.post("/predict/tabular", json={"zip": "33127"}).status_code == 200
    assert client.post("/predict/tabular", json={"zip": "99999"}).status_code == 404
    assert client.post("/recommend/B0001?k=3").json()["recommended"]
    assert client.post("/forecast/ts", json={"zip": "33127"}).status_code == 200
    assert client.get("/policy/gridworld").status_code == 200
