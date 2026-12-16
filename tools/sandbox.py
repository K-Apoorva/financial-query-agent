"""Runs model-written pandas code in a throwaway Docker container.

The container has no network, no access to this machine's files or environment
variables, and limits on memory, CPU, processes and time. If it cannot be used, the
code is not run: there is deliberately no fallback to exec() in this process.

Build the image once: docker build -t nlq-sandbox sandbox
"""

import json
import subprocess
import threading
import uuid

from data.loader import DATASET

IMAGE = "nlq-sandbox"
TIMEOUT_SECONDS = 30  # includes starting the container
MAX_REPLY_BYTES = 20_000_000

_DOCKER_RUN = [
    "docker", "run", "--rm", "--interactive",
    "--pull", "never",  # never fetch an image of this name from the internet
    "--network", "none",
    "--read-only",
    "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges",
    "--memory", "512m", "--memory-swap", "512m",
    "--cpus", "1",
    "--pids-limit", "64",
]

_DATASET_CSV = DATASET.to_csv(index=False)


def _error(message: str) -> dict:
    return {"status": "error", "error": message}


def _unavailable(reason: str) -> dict:
    message = (
        f"Code execution is unavailable: {reason} "
        "Do not retry. Tell the user that the query could not be run, and why."
    )
    return {**_error(message), "unavailable": True}


def _run_container(job: bytes) -> dict:
    name = f"nlq-{uuid.uuid4().hex}"
    try:
        proc = subprocess.Popen(
            [*_DOCKER_RUN, "--name", name, IMAGE],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    except FileNotFoundError:
        return _unavailable("Docker is not installed.")

    stopped = []

    def stop(reason: str):
        stopped.append(reason)
        # Killing the docker command alone would leave the container running.
        subprocess.run(["docker", "kill", name], capture_output=True)
        proc.kill()

    def send():
        try:
            proc.stdin.write(job)
            proc.stdin.close()
        except OSError:
            pass  # the container exited early; its exit code says why

    errors = []
    threads = [
        threading.Thread(target=send, daemon=True),
        threading.Thread(target=lambda: errors.append(proc.stderr.read(MAX_REPLY_BYTES)), daemon=True),
    ]
    timer = threading.Timer(TIMEOUT_SECONDS, stop, [f"The code took longer than {TIMEOUT_SECONDS} seconds."])
    timer.start()
    for t in threads:
        t.start()
    try:
        reply = proc.stdout.read(MAX_REPLY_BYTES + 1)
        if len(reply) > MAX_REPLY_BYTES:
            stop("The result was too large.")
        proc.wait()
    finally:
        timer.cancel()
    for t in threads:
        t.join(timeout=5)

    if stopped:
        return _error(stopped[0])
    if proc.returncode != 0:
        detail = b"".join(errors).decode("utf-8", "replace")
        if "No such image" in detail:
            return _unavailable(f"build the sandbox first with: docker build -t {IMAGE} sandbox.")
        # Docker exits with 125 when it cannot start a container, but with 1 when it is not running.
        if proc.returncode == 125 or "docker daemon" in detail or "docker API" in detail or "error during connect" in detail:
            return _unavailable("start Docker Desktop and try again.")
        return _error("The code was stopped. It may have used too much memory.")
    try:
        outcome = json.loads(reply)
    except ValueError:
        outcome = None
    # The reply comes from untrusted code, so check its shape before using it.
    if not isinstance(outcome, dict) or outcome.get("status") not in ("success", "error"):
        return _error("The code did not return a usable result.")
    if outcome["status"] == "error":
        return _error(str(outcome.get("error")))
    if not all(
        isinstance(outcome.get(key), list) and all(isinstance(row, dict) for row in outcome[key])
        for key in ("result", "trend_data")
    ):
        return _error("result must be a DataFrame and trend_data a list of dicts.")
    return outcome


def run_code(code: str) -> dict:
    """Run the code and return status, result, trend_data, row_count and code."""
    # Strip markdown fences if the model adds them
    if code.startswith("```"):
        code = "\n".join(l for l in code.splitlines() if not l.startswith("```")).strip()
    job = json.dumps({"code": code, "dataset_csv": _DATASET_CSV}).encode("utf-8")
    outcome = _run_container(job)
    return {**outcome, "row_count": len(outcome.get("result", [])), "code": code}
