"""Runs inside the sandbox container: reads a job on stdin, writes the outcome on stdout.

Both are JSON. The job is {"code": ..., "dataset_csv": ...}.
"""

import io
import json
import os
import sys

import pandas as pd


def plain(value):
    """Turn pandas and numpy values into ones JSON can hold."""
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if hasattr(value, "item"):
        value = value.item()
    return value if isinstance(value, (str, int, float, bool, type(None))) else str(value)


def run(job: dict) -> dict:
    dataset = pd.read_csv(
        io.StringIO(job["dataset_csv"]),
        float_precision="round_trip",
        # Only an empty cell is missing. A ticker such as "NA" must stay text.
        keep_default_na=False,
        na_values=[""],
    )
    ns = {"DATASET": dataset, "pd": pd}
    try:
        exec(compile(job["code"], "<run_code>", "exec"), ns)
        result = ns.get("result", pd.DataFrame()).to_dict(orient="records")
        return {"status": "success", "result": plain(result), "trend_data": plain(ns.get("trend_data", []))}
    except Exception as e:
        return {"status": "error", "error": f"{type(e).__name__}: {e}"}


job = json.load(sys.stdin)
# Keep anything the code prints out of the reply.
reply = os.fdopen(os.dup(1), "w", encoding="utf-8")
os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
json.dump(run(job), reply)
reply.close()
