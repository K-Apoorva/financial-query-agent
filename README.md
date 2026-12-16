# Financial query agent

Ask questions about company financials in plain English. The agent asks you to clarify anything vague, writes pandas code to find the answer, runs that code in an isolated container, and returns a table, a chart and a short explanation.

Built with LangGraph, LiteLLM, pandas, Docker and FastAPI.

| You ask | It does |
|---|---|
| List companies with ROE > 35 in fiscal year 2024 | Runs the query and shows the companies |
| Companies with high ROCE | Asks what "high" means, with options to pick from |
| List companies with ROE > 900 | Finds no match and offers to change the limit |

## How it works

```
Question
  -> LangGraph loop: the model asks a question back, or calls a tool
       get_stats    the range and average of a metric
       run_code     pandas code, run in the Docker sandbox
       render_plot  a bar, line or scatter chart
  -> Answer, with the reasoning steps and a confidence score
```

**Model-written code is treated as untrusted.** Each query runs in its own throwaway container with no network, no access to your files or API keys, and limits on memory, CPU and time. Without Docker, the agent refuses to run queries. See [`tools/sandbox.py`](tools/sandbox.py).

## Set up

Needs Python 3.12 or newer, [Docker](https://docs.docker.com/get-docker/) and an API key for a model provider. Groq is the default.

1. Install the packages and build the sandbox:

   ```bash
   pip install -r requirements.txt
   docker build -t nlq-sandbox sandbox
   ```

2. Copy `.env.example` to `.env`. Set `MODEL=groq/openai/gpt-oss-120b` and your `GROQ_API_KEY`.

3. Add your dataset as `data/data.xlsx`. It is not included in this repository. It needs one row per company per fiscal year, with these columns:

   | Column in the file | Name in the agent |
   |---|---|
   | Ticker | `company` |
   | Fiscal Year | `year` |
   | ROE | `ROE` |
   | Return on Capital Employed (%) | `ROCE` |
   | Return on Assets (%) | `ROA` |
   | Net Profit Margin (%) | `net_profit_margin` |
   | Basic EPS (Rs.) | `EPS` |
   | Earnings Yield | `earnings_yield` |
   | Enterprise Value (Cr.) | `enterprise_value` |
   | Price/BV (X) | `PB` |
   | Price/Net Operating Revenue | `price_to_revenue` |
   | Revenue from Operations/Share (Rs.) | `revenue_per_share` |

## Run

With Docker running:

```bash
python -m uvicorn api:app --port 8000
```

Then open http://localhost:8000. Other ways to use it:

| Command | What it does |
|---|---|
| `python main.py` | Chat in the terminal |
| `python app.py` | Gradio interface |
| `python ask.py "Top 5 companies by ROCE in fiscal year 2023"` | Answers one question and prints JSON, for scripts and automated tests |

## Test

No API key needed, but the tests read `data/data.xlsx`.

```bash
python test_flow.py
python -m pytest test_ask.py
python -m pytest test_sandbox.py   # needs Docker
```

The sandbox tests check that answers match pandas, and that code which tries to read keys, reach the network, write files or run forever is stopped.

## Layout

| Path | What it holds |
|---|---|
| `agent/` | The agent, its LangGraph loop and its prompts |
| `tools/` | The sandbox, charts and query checks |
| `sandbox/` | The container image that runs model-written code |
| `data/loader.py` | Loads the dataset and renames its columns |
| `api.py`, `frontend/` | Web API and page |
| `ask.py` | One question in, one structured answer out |
| `evals/` | Questions with known answers, for scoring the agent with [ShipSafe](https://github.com/K-Apoorva/shipsafe) |
| `docs/` | Design notes from earlier versions; some details have changed since |

## Credits

Started as a team project by Atharva Kulkarni, Arshal Agarwal and Apoorva Kulkarni. This repository is Apoorva's continuation of it.
