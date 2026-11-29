"""Data contracts: the immutable inputs and the run-log schema look the way every component expects."""
import csv

import pandas as pd
import pytest
import yaml

from src.common import redfin
from src.mlops import utils

CFG = yaml.safe_load((utils.ROOT / "configs" / "default.yaml").read_text(encoding="utf-8"))


def test_redfin_has_required_columns_and_unique_zip_months():
    df = redfin.load(utils.ROOT / CFG["data"]["redfin"])
    assert set(redfin.REQUIRED) <= set(df.columns)
    assert not df.duplicated([redfin.ZIP, redfin.PERIOD]).any()
    assert df[redfin.ZIP].str.fullmatch(r"3[34]\d{3}").all()


def test_split_keeps_a_nine_month_gap_and_labels_are_binary():
    tab = redfin.build_tabular(redfin.load(utils.ROOT / CFG["data"]["redfin"]))
    masks = redfin.split_masks(tab, CFG["split"])
    for k, m in masks.items():
        assert set(tab.loc[m, "target"].unique()) <= {0, 1}, k
    bad = dict(CFG["split"], val_start="2024-09-01")
    with pytest.raises(ValueError):
        redfin.split_masks(tab, bad)


def test_graph_edges_are_synthetic_buyers_to_known_zips():
    e = pd.read_csv(utils.ROOT / CFG["data"]["graph_edges"], dtype=str)
    assert list(e.columns) == ["customer", "product"]
    assert e["customer"].str.fullmatch(r"B\d{4}").all()          # synthetic ids, no real people
    assert not e.duplicated().any()
    zips = set(redfin.load(utils.ROOT / CFG["data"]["redfin"])[redfin.ZIP])
    assert set(e["product"]) <= zips


def test_gridworld_is_5x5_with_one_goal():
    with open(utils.ROOT / CFG["data"]["gridworld"], newline="") as f:
        g = [[float(v) for v in r] for r in csv.reader(f)]
    assert len(g) == 5 and all(len(r) == 5 for r in g)
    assert sum(v == 10 for r in g for v in r) == 1


def test_run_log_rejects_rows_that_break_the_schema(tmp_path):
    row = {f: "x" for f in utils.FIELDS} | {"component": "neural", "params_json": "{}", "seed": 42}
    utils.log_row(tmp_path / "log.csv", **row)
    with pytest.raises(ValueError):
        utils.log_row(tmp_path / "log.csv", **{k: v for k, v in row.items() if k != "seed"})
    with pytest.raises(ValueError):
        utils.log_row(tmp_path / "log.csv", **(row | {"component": "other"}))
    with pytest.raises(ValueError):
        utils.log_row(tmp_path / "log.csv", **(row | {"params_json": "x" * 300}))


def test_committed_run_log_spans_components():
    path = utils.ROOT / "outputs" / "run_log.csv"
    if not path.exists():
        pytest.skip("run python src/integration/orchestrate.py --stages all first")
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    assert list(rows[0]) == utils.FIELDS
    assert len({r["run_id"] for r in rows}) >= 10
    assert {r["component"] for r in rows} >= {"classic", "neural", "sequential", "graph", "rl", "generative"}
    assert all(len(r["data_hash"]) == 64 and len(r["config_hash"]) == 64 for r in rows)
