"""Ask the agent one question and get a structured answer, without a chat session.

For automated testing, such as with ShipSafe. Charts are still made if the agent wants one.

    from ask import ask
    answer = ask("companies with ROE > 35 in 2024")

From another program, run it as a command. It prints only JSON on stdout:

    python ask.py "companies with ROE > 35 in 2024"
    python ask.py --serve      # many questions; see serve() below
"""

import contextlib
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass, field

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

from langgraph.errors import GraphRecursionError

from agent.agent import DEFAULT_MODEL, NLQueryAgent
from utils.clean import without_nan
from utils.cost import track_cost

_OPTION = re.compile(r"^\W*[A-D]\)", re.MULTILINE)


@dataclass
class Answer:
    # answered       the query ran and found rows
    # no_match       the query ran and found nothing
    # clarification  the agent asked a multiple-choice question instead of answering
    # no_query       the agent replied in words without running a query
    # error          the agent's code failed, or it never finished
    status: str
    reply: str = ""
    companies: list[str] = field(default_factory=list)  # in result order, no repeats
    rows: list[dict] = field(default_factory=list)
    trend: list[dict] = field(default_factory=list)
    code: str = ""
    error: str | None = None
    model: str = ""
    seconds: float = 0.0
    cost_usd: float | None = 0.0  # None when the price of the model is not known


def ask(question: str, model: str | None = None) -> Answer:
    """Answer one question in a fresh session.

    Raises if the agent could not be tested at all, such as when Docker is off or the
    model provider fails. Those say nothing about how good the agent is.
    """
    agent = NLQueryAgent(model=model or DEFAULT_MODEL)
    reply, error = "", None
    start = time.perf_counter()
    with track_cost() as cost:
        try:
            reply = agent.chat(question)
        except GraphRecursionError:
            error = "The agent kept calling tools and never answered."
    seconds = time.perf_counter() - start

    result = agent.last_result or {}
    if result.get("unavailable"):
        raise RuntimeError(result["error"])
    if error is None and result.get("status") == "error":
        error = result["error"]

    if error:
        status = "error"
    elif result:
        status = "answered" if result["row_count"] else "no_match"
    else:
        status = "clarification" if _OPTION.search(reply) else "no_query"

    rows = result.get("result", [])
    return Answer(
        status=status,
        reply=reply,
        companies=list(dict.fromkeys(str(r["company"]) for r in rows if r.get("company"))),
        rows=rows,
        trend=result.get("trend_data", []),
        code=result.get("code", ""),
        error=error,
        model=agent.model,
        seconds=round(seconds, 2),
        cost_usd=cost.total(),
    )


def to_json(answer: Answer) -> dict:
    return without_nan(asdict(answer))


def serve(lines, reply) -> None:
    """Answer many questions without starting again for each one.

    Each line is a question as a JSON string. Each reply is {"answer": ...}, or
    {"failed": reason} if the agent could not be tested.
    """
    for line in lines:
        try:
            # Other code prints progress messages. Keep them out of the JSON.
            with contextlib.redirect_stdout(sys.stderr):
                outcome = {"answer": to_json(ask(json.loads(line)))}
        except Exception as e:
            outcome = {"failed": f"{type(e).__name__}: {e}"}
        print(json.dumps(outcome), file=reply, flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('Usage: python ask.py "your question"  or  python ask.py --serve')
    if sys.argv[1] == "--serve":
        serve(sys.stdin, sys.stdout)
    else:
        with contextlib.redirect_stdout(sys.stderr):
            answer = ask(sys.argv[1])
        print(json.dumps(to_json(answer)))
