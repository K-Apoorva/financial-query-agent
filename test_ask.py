"""Tests for ask.py and the web API, with a scripted model in place of the real one.
No API key or Docker needed. Run: python -m pytest test_ask.py
"""
import io
import json
import types

import litellm
import pytest
from fastapi.testclient import TestClient

import api
import tools.sandbox
from ask import ask, serve

NAN = float("nan")
MCQ = "What threshold defines high?\n\nA) > 10\nB) > 15\nC) Custom"


def says(text):
    return litellm.Message(role="assistant", content=text)


def calls(name, **args):
    function = {"name": name, "arguments": json.dumps(args)}
    return litellm.Message(role="assistant", content=None, tool_calls=[{"id": "1", "type": "function", "function": function}])


RUN = calls("run_code", code="the code", intent=["filter"], metrics=["ROE"])
PLOT = calls("render_plot", plot_type="bar", y_metric="ROE", title="t", reason="r")


@pytest.fixture
def scripted(monkeypatch, tmp_path):
    """scripted(messages, rows=..., error=...) sets what the model says and the code returns."""
    monkeypatch.setattr("agent.agent._OUTPUTS_DIR", str(tmp_path))
    monkeypatch.setattr("tools.plot._OUTPUTS_DIR", str(tmp_path))

    def script(messages, rows=(), price=0.001, **failure):
        queue = list(messages)
        # The last message repeats, like a model stuck in a loop
        reply = lambda **_: types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=queue.pop(0) if len(queue) > 1 else queue[0])],
            _hidden_params={"response_cost": price},
        )
        outcome = {"status": "success", "result": list(rows), "trend_data": []}
        if failure:
            outcome = {"status": "error", **failure}
        monkeypatch.setattr(litellm, "completion", reply)
        monkeypatch.setattr(
            tools.sandbox, "run_code", lambda code: {**outcome, "row_count": len(rows), "code": code}
        )

    return script


def test_answer(scripted):
    scripted([RUN, says("Two firms.")], rows=[{"company": "B", "ROE": 40.0}, {"company": "A", "ROE": 39.0}, {"company": "B", "ROE": 38.0}])
    a = ask("companies with ROE > 35")
    assert (a.status, a.companies, a.code, a.reply) == ("answered", ["B", "A"], "the code", "Two firms.")
    assert a.cost_usd == pytest.approx(0.002)  # two model calls


@pytest.mark.parametrize("reply", [MCQ, MCQ.replace("A)", "**A)**"), MCQ.replace("A)", "- A)")])
def test_question_back_is_not_an_answer(scripted, reply):
    scripted([calls("get_stats", metric="ROE"), says(reply)])
    a = ask("companies with ROE > 35")
    assert (a.status, a.companies) == ("clarification", [])


def test_no_match_is_not_a_clarification(scripted):
    scripted([RUN, says("No companies matched.\nWould you like to:\nA) Lower\nB) Keep")])
    assert ask("companies with ROE > 900").status == "no_match"


def test_reply_without_a_query(scripted):
    scripted([says("PE is not available.")])
    assert ask("companies with PE < 5").status == "no_query"


def test_failed_code(scripted):
    scripted([RUN, says("Sorry.")], error="KeyError: 'x'")
    a = ask("companies with ROE > 35")
    assert (a.status, a.error) == ("error", "KeyError: 'x'")


def test_endless_tool_calls_are_the_agents_fault(scripted):
    scripted([RUN], rows=[{"company": "A"}])
    a = ask("companies with ROE > 35")
    assert a.status == "error" and "never answered" in a.error


def test_docker_off_is_not_the_agents_fault(scripted):
    scripted([RUN, says("Sorry.")], error="Code execution is unavailable", unavailable=True)
    with pytest.raises(RuntimeError, match="unavailable"):
        ask("companies with ROE > 35")


def test_serve_answers_each_line_and_survives_failures(scripted):
    scripted([RUN, says("One firm.")], rows=[{"company": "A", "PB": NAN}])
    reply = io.StringIO()
    serve(['"companies with ROE > 35"\n', "not json\n"], reply)
    good, bad = [json.loads(line) for line in reply.getvalue().splitlines()]
    assert good["answer"]["companies"] == ["A"] and good["answer"]["rows"][0]["PB"] is None
    assert "JSONDecodeError" in bad["failed"]


def test_vague_first_question_does_not_crash(scripted, monkeypatch):
    """Groq rejects a question back while tool_choice is "required"."""
    scripted([says(MCQ)])
    answer = litellm.completion

    def strict(**request):
        if request["tool_choice"] == "required":
            raise litellm.BadRequestError("tool_use_failed", model="m", llm_provider="groq")
        return answer(**request)

    monkeypatch.setattr(litellm, "completion", strict)
    monkeypatch.setattr("time.sleep", lambda _: None)
    assert ask("Show me good companies").status == "clarification"


def test_unknown_price_is_none(scripted):
    scripted([says("Hello.")], price=None)
    assert ask("hi").cost_usd is None


def web_chat():
    client = TestClient(api.app)
    session = client.post("/session/new", json={}).json()["session_id"]
    response = client.post("/chat", json={"session_id": session, "message": "companies with ROE > 35"})
    assert response.status_code == 200
    return response.json()["result"]


def test_web_api_sends_blanks_as_null(scripted):
    scripted([RUN, says("One firm.")], rows=[{"company": "A", "ROE": 40.0, "PB": NAN}])
    assert web_chat()["data"] == [{"company": "A", "ROE": 40.0, "PB": None}]


def test_web_api_sends_charts(scripted):
    scripted([RUN, PLOT, says("One firm.")], rows=[{"company": "A", "ROE": 40.0}])
    result = web_chat()
    assert result["plot_base64"]
    assert result["visualization"]["plot_type"] == "bar"
