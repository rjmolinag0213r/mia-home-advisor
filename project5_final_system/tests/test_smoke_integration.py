"""Smoke test: the whole DAG runs end to end and logs every component."""
import csv


def test_all_stages_run_and_log(quick_run):
    out, report = quick_run
    for stage in ("generative", "classic", "neural", "sequential", "graph", "rl"):
        assert stage in report, stage
    rows = list(csv.DictReader(open(out / "run_log.csv", encoding="utf-8")))
    assert {r["component"] for r in rows} == {"classic", "neural", "sequential", "generative", "graph", "rl"}
    assert len({r["run_id"] for r in rows}) >= 10
    pngs = {p.name for p in (out / "artifacts").glob("*.png")}
    assert {"neural_reliability_diagram.png", "sequential_forecasts.png", "graph_hit_at_k.png",
            "rl_policy_heatmap.png", "rl_return_curve.png"} <= pngs


def test_synthetic_rows_never_reach_test(quick_run):
    gen = quick_run[1]["generative"]
    assert gen[0.0]["n_synthetic"] == 0 and gen[0.25]["n_synthetic"] > gen[0.1]["n_synthetic"] > 0
