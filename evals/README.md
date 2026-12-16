# Tests for answer quality

[ShipSafe](https://github.com/K-Apoorva/shipsafe) asks this agent the questions in `cases.yaml` and scores its answers, to catch a change that makes it worse.

Needs [uv](https://docs.astral.sh/uv/), Docker, this repository's `.env` and `data/data.xlsx`. From the ShipSafe folder, with the path to this repository:

```bash
uv run shipsafe eval --config ../financial-query-agent/evals/shipsafe.yaml --repeats 1
uv run shipsafe approve --config ../financial-query-agent/evals/shipsafe.yaml
uv run shipsafe gate --config ../financial-query-agent/evals/shipsafe.yaml
```

`eval` scores the agent, `approve` makes that run the baseline, and `gate` blocks a version that is worse than the baseline.

Free API plans can run out during a run. Add `--resume` to continue one that stopped, or `--only rank` to run only the cases whose id starts with `rank`.

After changing the cases or the data, run `python evals/check_cases.py`. It recomputes every expected list.
