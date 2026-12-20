# Extension design note

This fork extends AgriVibe with two cases from the extension sprint:

- **Case 5, Ask First**: one short clarifying question when an important detail is missing, before any specialist runs.
- **Case 1, The Fifth Specialist**: a Market Agent backed by its own small MCP server with made-up paddy prices.

Both cases change **routing**, the orchestrator's main job, so they are described together. See
[architecture.md](architecture.md) for the diagram and [evaluation.md](evaluation.md) for the evidence that they work.

---

## Case 5: Ask First

### Problem

A new farmer types "Should I spray?". AgriVibe does not know which field, or what the spray is for. In the baseline,
the orchestrator's model decided by itself what to do: sometimes it guessed, sometimes it called tools and wrote a
long list of fields. Nothing in the `/chat` response said "this reply is a question".

### Design

Ask First is a **middleware on the orchestrator** (`backend/src/agrivibe/agents/orchestrator/ask_first.py`). Its
`abefore_agent` hook runs once at the start of every turn, after the guardrails and before the orchestrator's model.

1. **Rules in code.** A table says what each question type needs:

   | Question type | Needs |
   | --- | --- |
   | decision | field + problem |
   | field_state | field |
   | knowledge (including market prices) | nothing |
   | other | nothing |

2. **The model only understands the message.** A small structured-output call (`make_classifier`) reads the last
   8 lines of the conversation and fills in an `Understanding`: question type, field, problem.
3. **Known details are reused.** `known_field()` looks, in order, for a field ID the farmer typed (a regex,
   `SL-PADDY-...`), this thread's saved requirements, and the farmer's saved field in the store.
4. **Ask or continue.** If something is missing and fewer than 2 questions were asked in a row, the hook replies with
   one short question, sets `status: "needs_clarification"`, and returns `jump_to: "end"`, so no specialist can run.
   Otherwise the orchestrator runs exactly as before.
5. **Fail open.** If the classifier fails, the message goes through and `ask_first_unavailable` is recorded.

### Where it plugs in

| File | Change |
| --- | --- |
| `agents/orchestrator/ask_first.py` | New: rules table, classifier, `AskFirst` middleware |
| `agents/orchestrator/agent.py` | `ask_first` parameter; middleware order `[*guardrails, ask_first, remember_the_farm]` |
| `agents/orchestrator/memory.py` | State fields `status` and `clarifications` |
| `models/chat.py`, `service/chatting.py` | `status` in the `/chat` response, reset every turn |
| `config.py`, `dependencies.py`, `evals/harness.py` | `ASK_FIRST` setting (default `true`), wired in the app and the eval harness |
| `evals/harness.py`, `evals/run_evals.py` | Golden items can replay earlier messages (`history`, `earlier`) and check `status` |

### Alternatives considered

| Alternative | Why it was rejected |
| --- | --- |
| Only change the orchestrator prompt ("ask if the field is missing") | A prompt cannot guarantee that no agent runs first; `jump_to: "end"` can, and the rules can be tested |
| Keywords or regex for everything | Farmers write freely ("my field near the tank", "leaves turning yellow"); a regex is used only for field IDs, which have one fixed shape |
| Ask for field and problem in one question | The spec asks for one short question; short questions get clear answers |
| Fail closed when the classifier breaks | A broken check should not stop the whole chat |

### Trade-offs

- One extra small model call per turn (more latency and cost). `ASK_FIRST=false` removes it.
- Asking one detail at a time can take two questions; the limit of 2 caps it.

### Known limitation

The classifier can misjudge whether a problem was given. The max-2 rule stops loops and the orchestrator still
handles gaps. Paused conversations are also lost when the backend restarts, because the checkpointer is in memory.

---

## Case 1: The Fifth Specialist (Market Agent)

### Problem

Farmers ask "Should I sell my rice now or wait?" and no agent could see market prices.

### Design

1. **`market/`, a new FastMCP server**, run as its own Compose service (`market:8002`, not published). It reads
   two small CSV files, labelled as made up: 12 weekly prices (Nadu and Samba, 6 weeks) and a guaranteed price per
   variety. Two tools:
   - `get_price(variety, weeks_ago=0)`: 0 is the latest week in the data, 1 the week before.
   - `get_guaranteed_price(variety)`.
   Unknown varieties or weeks return clear errors (`UNKNOWN_VARIETY`, `WEEK_OUT_OF_RANGE`), never a price.
2. **Loaded at startup like FieldSat**, but optional: `load_market()` reuses the FieldSat loader and returns `None`
   when the server cannot be reached, so the backend still starts.
3. **A Market Agent** (`agents/market/`) built with `create_agent`, the market tools and the same specialist
   guardrails as the Weather Agent. A `MarketReportMiddleware` builds its report from the **tool replies**, never from
   the model's words, one flat entry per price (`nadu_2026-11-30_lkr_per_kg: 106`).
4. **`ask_market_agent`**, a new orchestrator tool. It saves a `market` finding in central memory:
   prices when it works; "Price information is unavailable" with empty data when the server was down at startup;
   an error finding with empty data when a call fails.
5. **Routing** in the orchestrator prompt: price questions go to the Market Agent only; "sell or wait" goes to Market
   and Weather, then Advisory; all other questions route as before. The Advisory Agent cites prices as `(market)`.
6. **Frontend** shows "Market agent" and each price as "Nadu 2026-11-30: 106 LKR/kg".

### Where it plugs in

| File | Change |
| --- | --- |
| `market/` | New service: data, server, tests, Dockerfile, `uv.lock` |
| `compose.yaml` | `market` service; backend gets `MARKET_URL`, `depends_on` with `required: false` |
| `.github/workflows/market.yml` | Lint and tests for the market folder |
| `core/mcp.py`, `config.py`, `main.py` | `load_market()`, `MARKET_URL`, loaded in the lifespan |
| `agents/market/` | New: Market Agent and `MarketReport` |
| `agents/orchestrator/tools.py`, `agent.py`, `prompts.py` | `ask_market_agent` and the routing rules |
| `agents/advisory/prompts.py` | Advisory cites `(market)` evidence |
| `agents/orchestrator/ask_first.py` | Price questions count as knowledge (no clarifying question) |
| `tests/fakes.py`, `evals/harness.py` | A fake market server for tests and the eval gate |
| `frontend/contracts/evidence.py` | Labels and the LKR/kg unit |

### Alternatives considered

| Alternative | Why it was rejected |
| --- | --- |
| Put prices in the knowledge base (Pinecone) | Prices are numbers by week, not passages; a tool gives exact values and clear errors |
| Market tools inside FieldSat | The spec asks for its own server, and separate services can fail separately |
| Make the market server required at startup | Then a price outage would take the whole advisor down; prices are optional |
| Copy the model's summary into the finding | A model can misread a number; taking values from the tool replies keeps the "no invented numbers" rule |

### Trade-offs

- One more container to build, deploy and watch.
- Prices are loaded once at startup; tools added to the server later need a backend restart.

### Known limitation

The data is made up and frozen: the "latest week" is always the last row (week of 7 Dec 2026), not today's week.
Inside one conversation the orchestrator may also reuse a price it already fetched instead of calling the Market
Agent again, so a long conversation could show a stale price.

---

## Model change

On 16 Dec 2026 the course API keys moved from `gpt-5.6-luna` to `gpt-6-luna`. The old model began returning
`403 model_not_found`, so `CHAT_MODEL` and `JUDGE_MODEL` defaults were changed in `config.py` (commit
`chore: switch to gpt-6-luna after the course model upgrade`). The eval gate passed with the new model.
