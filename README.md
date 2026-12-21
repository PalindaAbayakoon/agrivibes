# AgriVibe

A multi-agent paddy advisor for Sri Lankan farmers, extended with two cases from the extension sprint:

- **Case 5, Ask First**: one short clarifying question when an important detail is missing, before any agent runs.
- **Case 1, Market Agent**: a fifth specialist with its own MCP server (`market/`) of made-up paddy prices.

Design: [docs/extension.md](docs/extension.md) · Architecture: [docs/architecture.md](docs/architecture.md) ·
Evaluation: [docs/evaluation.md](docs/evaluation.md) · Deployment: [docs/deployment.md](docs/deployment.md)

**Live demo:** http://13.127.44.39:7860 (AWS EC2) · **Demo video:** https://youtu.be/LmlbGpRoH1I

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Docker with Compose v2
- OpenAI and Pinecone API keys
- Copernicus Data Space OAuth client credentials
- Langfuse keys (required for tracing)

## Run locally

```bash
cd fieldsat
uv sync
cp .env.example .env
uv run fieldsat --transport http --port 8001
```

```bash
cd market
uv sync
uv run market --port 8002
```

```bash
cd backend
uv sync
cp .env.example .env
uv run fastapi dev
```

```bash
cd frontend
uv sync
cp .env.example .env
AGRIVIBE_BACKEND_MODE=lesson2 uv run python app.py
```

## Run with Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
```

The app runs at http://localhost:7860. Compose starts four services: `fieldsat`, `market`, `backend` and
`frontend`. Only the frontend publishes a port. After changing `compose.yaml` or `.env`, run
`docker compose up -d` (not `restart`), so the containers are recreated with the new settings.

## Environment variables added by the extensions

| Variable | Default | Used by | Meaning |
| --- | --- | --- | --- |
| `ASK_FIRST` | `true` | backend | Case 5: ask one short question when a detail is missing. `false` turns it off |
| `MARKET_URL` | `http://127.0.0.1:8002/mcp` (Compose sets `http://market:8002/mcp`) | backend | Case 1: the market MCP server. Optional: without it, prices are "unavailable" |
| `CHAT_MODEL` | `openai:gpt-6-luna` | backend | Changed from `gpt-5.6-luna` after the course key upgrade |
| `JUDGE_MODEL` | `openai:gpt-6-luna` | evals | The LLM judge, changed with the chat model |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | none | backend | Tracing; required for this project |
| `LANGFUSE_ENVIRONMENT` | `production` in Compose | backend | Tags traces by environment |

The `/chat` response has a new field, `status`: `answered`, or `needs_clarification` when the reply is a short
question for the farmer (Case 5). A new finding, `market`, holds the prices the Market Agent fetched (Case 1).

## Tests

```bash
cd backend && uv run pytest
cd frontend && uv run pytest
cd fieldsat && uv run pytest
cd market && uv run pytest
```

Eval gate (needs `OPENAI_API_KEY`), from `backend/`:

```bash
uv run python -m evals.run_evals --set smoke --runs 2 --no-langfuse --no-pinecone
uv run python -m evals.gate
```

Other sets: `--set ask-first` (Case 5), `--set market` (Case 1), `--set full`. On Windows, set
`$env:PYTHONUTF8 = "1"` first.
