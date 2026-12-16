import os
import json
import litellm
from tools.sandbox import run_code
from tools.validate import validate_query
from agent.prompts import CODEGEN_PROMPT

DEFAULT_MODEL = os.environ.get("MODEL", "groq/openai/gpt-oss-120b")


def _llm_generate_code(q: dict) -> str:
    user_msg = f"Query specification (JSON):\n{json.dumps(q, indent=2)}\n\nWrite the pandas code."
    resp = litellm.completion(
        model=DEFAULT_MODEL,
        messages=[
            {"role": "system", "content": CODEGEN_PROMPT},
            {"role": "user",   "content": user_msg},
        ],
        temperature=0,
    )
    code = resp.choices[0].message.content.strip()
    # Strip markdown fences if the model adds them anyway
    if code.startswith("```"):
        code = "\n".join(
            line for line in code.splitlines()
            if not line.startswith("```")
        ).strip()
    return code


def execute_query(q: dict) -> dict:
    valid, error = validate_query(q)
    if not valid:
        return {"status": "invalid", "error": error, "row_count": 0}

    return run_code(_llm_generate_code(q))
