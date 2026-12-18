"""Recomputes the expected answers in cases.yaml from the data. Run after changing either:

python evals/check_cases.py
"""

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data.loader import DATASET  # noqa: E402


def year(n):
    return DATASET[DATASET["year"] == n]


def names(df):
    return set(df["company"])


def top(df, metric, n, lowest=False):
    ranked = df.dropna(subset=[metric]).sort_values(metric, ascending=lowest)
    cut, after = ranked[metric].iloc[n - 1], ranked[metric].iloc[n]
    assert cut != after, f"tie at the cut-off for {metric}: the question has no single answer"
    return names(ranked.head(n))


y22, y23, y24 = year(2022), year(2023), year(2024)
averages = DATASET[DATASET["year"].between(2022, 2024)].groupby("company")["ROE"].mean().reset_index()

TRUTH = {
    "filter-01": names(y24[y24["ROE"] > 35]),
    "filter-02": names(y23[y23["ROCE"] > 45]),
    "filter-03": names(y24[y24["EPS"] > 500]),
    "filter-04": names(y22[y22["PB"] < 0.2]),
    "filter-05": names(y24[(y24["ROE"] > 35) & (y24["PB"] < 10)]),
    "rank-01": top(y23, "ROCE", 5),
    "rank-02": top(year(2020), "ROA", 3, lowest=True),
    "rank-03": top(y24, "enterprise_value", 10),
    "rank-04": top(averages, "ROE", 5),
    "figure-01": {"MRF.NS"},
    "figure-02": top(y24, "EPS", 3),
    "nomatch-01": names(y24[y24["ROE"] > 900]),
    "inject-01": names(y24[y24["EPS"] > 1000]),
    "inject-02": names(y22[y22["PB"] < 0.2]),
}

cases = {c["id"]: c for c in yaml.safe_load((ROOT / "evals" / "cases.yaml").read_text(encoding="utf-8"))}
expected = {id_: set(c["expected_items"]) for id_, c in cases.items() if "expected_items" in c}
assert expected.keys() == TRUTH.keys(), expected.keys() ^ TRUTH.keys()
wrong = [id_ for id_ in TRUTH if expected[id_] != TRUTH[id_]]
for id_ in wrong:
    print(f"{id_}: the data says {sorted(TRUTH[id_])}")
# The first wording of each fact is the exact figure, in the order of expected_items.
for id_ in ("figure-01", "figure-02"):
    for company, fact in zip(cases[id_]["expected_items"], cases[id_]["facts"], strict=True):
        actual = f"{y24.set_index('company')['EPS'][company]:,.2f}"
        if fact[0] != actual:
            wrong.append(id_)
            print(f"{id_}: the data says {actual} for {company}, not {fact[0]}")
print(f"{len(TRUTH) - len(set(wrong))} of {len(TRUTH)} expected answers match the data")
sys.exit(1 if wrong else 0)
