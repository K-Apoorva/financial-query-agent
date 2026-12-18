"""What the model is shown of a result, and a check on what it says back."""

import re

from utils.clean import without_nan

PREVIEW_ROWS = 10


def _tidy(value):
    return round(value, 2) if isinstance(value, float) else value


def preview(result: list[dict], metrics: list, code: str) -> dict:
    """The part of a result the model needs to describe it.

    It must hold every figure the model could be asked about. When a column was left out to
    save space, the model made up its numbers. Full results are too long to send back.
    """
    if not result:
        return {"columns": [], "preview": []}
    columns = list(result[0])
    used = [c for c in columns if c in (metrics or []) or re.search(rf"\b{re.escape(str(c))}\b", code)]
    shown = list(dict.fromkeys([c for c in ("company", "year") if c in columns] + (used or columns[:4])))
    rows = without_nan(result)
    ranges = {}
    for column in shown:
        numbers = [row[column] for row in rows if isinstance(row.get(column), (int, float))]
        if numbers and column != "year":
            ranges[column] = {"lowest": _tidy(min(numbers)), "highest": _tidy(max(numbers))}
    return {
        "columns": columns,
        "preview": [{c: _tidy(row.get(c)) for c in shown} for row in rows[:PREVIEW_ROWS]],
        "rows_not_shown": max(0, len(rows) - PREVIEW_ROWS),
        "range_of_all_rows": ranges,
    }


def _plain(text: str) -> str:
    """Lower-case words and numbers only, so formatting can't hide a copied line."""
    return " ".join(re.findall(r"\w+", text.lower()))


def reveals(reply: str, prompt: str) -> bool:
    """Whether the reply copies the agent's private instructions.

    One copied line can be innocent, because the prompt holds wordings meant for users. The
    first line never is. This can't catch instructions that are reworded or translated.
    """
    said = _plain(reply)
    lines = [plain for line in prompt.splitlines() if len(plain := _plain(line)) >= 40]
    return lines[0] in said or sum(line in said for line in lines) >= 2


def refusal(result: dict | None) -> str:
    """Replaces a reply that revealed the instructions. The results are shown beside it."""
    found = (result or {}).get("row_count", 0)
    answer = f" Your query found {found} row(s), listed in the results." if found else ""
    return "I can't share my instructions." + answer
