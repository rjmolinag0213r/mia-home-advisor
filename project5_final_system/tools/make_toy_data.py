"""Build the two small SYNTHETIC inputs under data/base/ (run once; outputs are committed and then immutable).

graph_edges.csv - buyer,zip "saved search" edges for 240 synthetic buyers. Each buyer has a home county and a
                  budget; they save 5-10 ZIPs whose latest Redfin median price fits the budget (80% in their
                  county, 20% anywhere). No real people: buyer ids are B0001...; only price and county drive it.
gridworld.csv    - 5x5 reward map for a home-tour route: 0 = street, -5 = flood-prone block, 10 = target home.
"""
import csv
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / "data" / "base"


def main(seed=7):
    rng = np.random.default_rng(seed)
    df = pd.read_csv(BASE / "redfin_zip_monthly.csv", dtype={"Region Name": str})
    latest = (df.sort_values("Period Begin").groupby("Region Name").tail(6)
              .groupby(["Region Name", "Source County"])["Median Sale Price NSA ($)"].median().dropna().reset_index())
    latest.columns = ["zip", "county", "price"]
    counties = latest["county"].unique()
    edges = set()
    for b in range(1, 241):
        county = rng.choice(counties, p=[0.45, 0.30, 0.25][:len(counties)])
        budget = float(np.exp(rng.normal(np.log(560_000), 0.45)))
        fit = latest[(latest["price"].between(budget * 0.75, budget * 1.25))]
        home = fit[fit["county"] == county]
        n = int(rng.integers(5, 11))
        n_home = min(len(home), int(round(n * 0.8)))
        picks = list(home.sample(n_home, random_state=int(rng.integers(1e9)))["zip"]) if n_home else []
        rest = fit[~fit["zip"].isin(picks)]
        if len(rest):
            picks += list(rest.sample(min(len(rest), n - len(picks)), random_state=int(rng.integers(1e9)))["zip"])
        for z in picks:
            edges.add((f"B{b:04d}", z))
    with open(BASE / "graph_edges.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["customer", "product"])
        w.writerows(sorted(edges))
    grid = [[0, 0, 0, -5, 10],
            [0, -5, 0, 0, 0],
            [0, 0, -5, -5, 0],
            [-5, 0, 0, 0, 0],
            [0, 0, -5, 0, 0]]
    with open(BASE / "gridworld.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(grid)
    print(f"{len(edges)} edges, {len({e[0] for e in edges})} buyers, {len({e[1] for e in edges})} ZIPs")


if __name__ == "__main__":
    main()
