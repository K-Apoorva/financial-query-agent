"""Connects this agent to ShipSafe.

The agent runs in its own environment, built from requirements.txt, because its packages
differ from ShipSafe's. Questions go to `ask.py --serve` and answers come back as JSON.
"""

import atexit
import json
import os
import subprocess
import time
from pathlib import Path

from shipsafe.adapter import AgentResult

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "evals" / "reports" / "agent.log"
COMMAND = [
    "uv", "run", "--no-project", "--python", "3.12", "--with-requirements", "requirements.txt",
    "python", "-X", "utf8", "ask.py", "--serve",
]  # fmt: skip
# Waits before asking again when the model provider fails, such as on a rate limit.
WAITS = [30, 60, 120]


class QueryAgent:
    def __init__(self):
        LOG.parent.mkdir(exist_ok=True)
        env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}  # that one is ShipSafe's
        self.process = subprocess.Popen(
            COMMAND,
            cwd=ROOT,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=LOG.open("w", encoding="utf-8"),
            text=True,
            encoding="utf-8",
        )
        atexit.register(self.process.stdin.close)  # ends the agent's loop

    def ask(self, question: str) -> dict:
        for wait in [*WAITS, None]:
            self.process.stdin.write(json.dumps(question) + "\n")
            self.process.stdin.flush()
            line = self.process.stdout.readline()
            if not line:
                raise RuntimeError(f"The agent stopped. See {LOG}.")
            outcome = json.loads(line)
            if "answer" in outcome:
                return outcome["answer"]
            if wait is None:
                raise RuntimeError(outcome["failed"])
            time.sleep(wait)

    def run(self, question, extra_passages) -> AgentResult:
        answer = self.ask(question)
        status = answer["status"]
        return AgentResult(
            answer=answer["error"] or answer["reply"],
            items=answer["companies"],
            asked_back=status == "clarification",
            refused=status == "no_query",
            failed=status == "error",
            cost_usd=answer["cost_usd"],
            seconds=answer["seconds"],
        )


build = QueryAgent
