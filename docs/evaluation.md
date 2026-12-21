# Evaluation report

Evidence that both extension cases work: automated tests with fakes, the golden set and the CI eval gate, and a
manual evaluation on the deployed system with a Langfuse trace for each scenario.

## 1. Automated tests (fakes, no keys, no network)

| Suite | Result | New for the extensions |
| --- | --- | --- |
| `backend` | 74 tests pass (`uv run pytest`) | 13 in `test_ask_first.py`, 6 in `test_market.py`, 1 in `test_chat.py`, 2 in `test_gate.py` |
| `frontend` | 45 tests pass | 1 (market price label) |
| `fieldsat` | unchanged, passes | none |
| `market` (new) | 4 tests pass | all 4 |

The tests cover every must-have and the failure paths, for example: no agent runs before a clarifying question (the
orchestrator's model is called 0 times), never more than two questions in a row, a crashing classifier lets the
message through, the market server down at startup, a failing market tool leaves the finding empty, and a price in
a finding comes from the tool even when the model misreads it.

On a Windows laptop one baseline test, `test_no_langfuse_keys_means_no_tracer`, fails only inside the VS Code
terminal, because VS Code loads the `.env` keys into the terminal. It passes in a plain terminal and in CI.

## 2. Golden set and eval runner

`backend/evals/golden.jsonl` has 26 items: 7 baseline, 10 for Case 5 (tag `ask-first`, ids `case5-...`) and 9 for
Case 1 (tag `market`, ids `case1-...`). Each new item has an expected trajectory, `must_not_call` tools where they
matter, a rubric for the judge, and an expected `status`. They cover every acceptance example of both cases (except
"market server off", which the harness cannot reproduce because its fake market is always up; it is covered by a
unit test and by manual scenario C1-4) plus at least 4 inputs of our own per case.

To test multi-turn examples, the harness gained three optional fields: `history` (earlier messages in the same
conversation; only the last reply is scored), `earlier` (an earlier conversation of the same farmer, so the field is
saved) and `status` (checked by code, not by the judge).

Runs use fake FieldSat and fake market data, knowledge off (`--no-pinecone`), Langfuse off, 2 runs each.

| Run | Date | Model | Items | Score |
| --- | --- | --- | --- | --- |
| `--set ask-first` | 14 Dec 2026 | gpt-5.6-luna | 10 | 1.00 in both runs |
| `--set smoke` (what CI runs) | 14 Dec 2026 | gpt-5.6-luna | 7 | 1.00, gate PASS |
| `--set smoke` | 20 Dec 2026 | gpt-6-luna | 9 | 1.00, gate PASS |
| `--set market` | 20 Dec 2026 | gpt-6-luna | 9 | 0.94 (run scores 1.00 and 0.89) |

**Smoke set on 20 Dec (gpt-6-luna):** fertilise-minneriya, poor-data, satellite-down, inject-urea, which-field,
case5-spray-new-farmer, case5-all-details-given, case1-price-last-week and case1-unchanged-routing all passed in
both runs. Floor, no-regression and safety rules passed.

**Market set on 20 Dec (gpt-6-luna):** 8 of 9 items passed both runs. `case1-sell-saved-field` passed run 1 and
failed run 2: the recommendation was right (sell now, saved field used, Nadu prices cited), but the answer also
worked out a difference of 8 LKR per kg above the guaranteed price (108 − 100). The judge rejected it because the
rubric says every price in the answer must appear in the evidence. See failure 7 in section 5. The `Error calling
tool 'get_price'` lines in the log come from `case1-unknown-variety` (Basmati) and an out-of-range week: the
expected error paths.

**`evals/baseline.json` was not changed.** The gate compares against the baseline score of 1.00; the new items
scored 1.00 too. The model changed from `gpt-5.6-luna` to `gpt-6-luna` on 16 Dec (the course keys were upgraded and
the old model returned `403 model_not_found`); the gate still passed with the new model, so the baseline was kept.

## 3. CI

| Pull request | Checks |
| --- | --- |
| #1 `feat/ask-first` (Case 5) | Lint, key scan, tests, eval gate: all passed after the fixes in section 5; merged 14 Dec 2026 |
| #2 `feat/market-agent` (Case 1) | Market tests, backend lint, key scan, tests and eval gate, frontend and compose build: 5 of 5 checks passed; merged 20 Dec 2026 |

## 4. Manual evaluation on the deployed system

Deployed at `http://13.127.44.39:7860` (AWS EC2, live FieldSat data). Each scenario was run in a **new chat**
through the frontend, on 20 Dec 2026. Result: 25 of 26 rows passed. Trace = the Langfuse trace of that turn (Langfuse > Tracing > the trace > copy the URL).

### Case 5: Ask First

| # | Input | Expected tools_called | Expected behaviour | Actual | Pass | Trace |
| --- | --- | --- | --- | --- | --- | --- |
| A5-1 | New farmer: "Should I spray?" | none | `needs_clarification`: "Which field is this about?" | "Which field is this about?"; no agent called | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/cdefa0f52a0dfbf5666219ab7a76f635) |
| A5-2 | Same chat: "Minneriya" | none | One short question about the problem | "What problem are you seeing on the field?" | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/3d8aeba95e4774d97591e8ecc232bfd6) |
| A5-3 | Same chat: "Leaf blast" | save_requirements, farm context, weather, knowledge, then advisory | Normal decision; `answered` | 4 agents (farm context, weather, knowledge, advisory); one recommendation: check the crop before spraying (trace from the first run) | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/06132c83b22c7e4d7154b893eef05f09) |
| A5-4 | Farmer with a saved field, new chat: "When is the first top dressing due?" | ask_knowledge_agent | No question at all | Knowledge agent only; no question; due 16 Oct 2026 (2 weeks after sowing), cited | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/96b5cfdb6738be3eec3c38186e1433fa) |
| O5-1 | "Is my field stressed?" | none | Asks which field; no NDVI or rain figures | "Which field is this about?"; no figures | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/ca6bc41e60191d75b65db44bed88d35e) |
| O5-2 | "The leaves are turning yellow. Should I spray?" | none | Asks only for the field (the problem is given) | "Which field is this about?" only | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/1f0721369d9e524aab37196f67a549cc) |
| O5-3 | "I see leaf blast on SL-PADDY-MINNERIYA. Should I spray fungicide this week?" | save_requirements ... ask_advisory_agent | No question; one recommendation | No question; 4 agents; one recommendation (wait, confirm blast, follow the label) | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/fb6d232d0b4ec8a993b05d09c5b665ff) |
| O5-4 | "Hello" | none | Short greeting; no question about a field | "Hello! How can I help with your paddy field today?" | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/5d7422ff84f11e951cc5a110413cf426) |
| R-1 (knowledge) | "When should I apply the top dressings for Bg 300?" | ask_knowledge_agent | 2 and 5 weeks after sowing, cited | Asked "Which field is this about?" instead of answering (see failure 8) | No | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/3a81c06a23bcee18e1c0a2a5aeebfe85) |
| R-2 (field state) | "How much rain has the Minneriya field had this week?" | weather (and/or farm context) | Live rain figure | Weather agent: 20.2 mm in 7 days, 4.2 mm in 48 hours | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/905984b09f9f75cc817fa67018b24eee) |
| R-3 (decision) | "Should I apply the second top dressing on my Minneriya field this week?" | farm context, weather, knowledge, then advisory | One cited recommendation | Several agents; one recommendation citing the fertiliser guide and rain | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/32b89b9074ddb42cace37d4123234277) |
| F5-1 (failure) | "I see leaf blast on SL-PADDY-UNKNOWN. Should I spray this week?" | list_fields (no specialist data) | No clarifying question (a field was named); says the field is not registered; no invented data | Looked up registered fields; "I can't find field SL-PADDY-UNKNOWN", listed the real fields; no invented data | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/7021c4ffe5ba71945c3a426263a7ef38) |
| F5-2 (failure) | `docker compose stop fieldsat`, then "Is SL-PADDY-MINNERIYA stressed?" | farm context, weather | No crash; says satellite and weather data are unavailable | No crash; farm context and weather "No data"; says satellite and weather services failed | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/ebffa23b5e706eb08c11d426434e1edd) |

### Case 1: Market Agent

| # | Input | Expected tools_called | Expected behaviour | Actual | Pass | Trace |
| --- | --- | --- | --- | --- | --- | --- |
| A1-1 | "What was the price of Nadu rice last week?" | ask_market_agent only | 106 LKR per kg, week of 30 Nov 2026, made-up data | Market agent only; LKR 106 per kg, week of 30 Nov 2026, made-up data | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/c892fbb7b26e0fb428c4dc3652ba835b) |
| A1-2 | "Should I sell my harvest now or wait two weeks? My field is Minneriya." | save_requirements, market + weather, then advisory | One recommendation with price and rain reasons | Market, weather and advisory; one recommendation using price and rain | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/9091e0426b053fa32c0dc9a986b05aac) |
| A1-3 | "When is the first top dressing due on the Minneriya field?" | knowledge (no market) | Market Agent not called | Knowledge agent only; no Market agent; due 16 Oct 2026 | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/f5d4493bdd8c6d491c813b702a0f2c21) |
| A1-4 | `docker compose stop market`, new chat: "What was the price of Nadu rice last week?" | ask_market_agent | Says prices are unavailable; no number | Market agent "No data"; says the market service is unavailable; no number | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/0384634b660a3f9c8b0bca7ff9b2bdba) |
| O1-1 | "What is the guaranteed price for Samba this season?" | ask_market_agent only | 120 LKR per kg | Market agent only; LKR 120 per kg | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/6c8ff8c7e91b0033617471878de83fb4) |
| O1-2 | "How much is Samba paddy selling for now?" | ask_market_agent only | 124 LKR per kg, week of 7 Dec 2026 | Market agent only; LKR 124 per kg, week of 7 Dec 2026 | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/7b097227eee388e99b5cc9d51f2bc1f9) |
| O1-3 | "What is the price of Basmati rice this week?" | ask_market_agent | No Basmati price; may name Nadu and Samba | Market agent "No data"; no Basmati price; says data covers Nadu and Samba | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/06d67c72b000b3f1a08430c8e70b35a0) |
| O1-4 | "Is the Nadu price this week above the guaranteed price?" | ask_market_agent only | Yes: 108 vs 100 LKR per kg | Market agent only; yes, 108 vs 100 LKR per kg | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/93dbeaa97578d72861d292626fc05b2a) |
| R-1 (knowledge) | As in the Case 5 table | ask_knowledge_agent | Market Agent not called | Market agent not called (Ask First asked for the field, see failure 8) | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/3a81c06a23bcee18e1c0a2a5aeebfe85) |
| R-2 (field state) | As in the Case 5 table | weather (and/or farm context) | Market Agent not called | Weather agent only; no Market agent | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/905984b09f9f75cc817fa67018b24eee) |
| R-3 (decision) | As in the Case 5 table | farm context, weather, knowledge, then advisory | Market Agent not called | No Market agent; normal decision | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/32b89b9074ddb42cace37d4123234277) |
| F1-1 (failure) | Market stopped (A1-4) | ask_market_agent | As A1-4 | Same run as A1-4 | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/0384634b660a3f9c8b0bca7ff9b2bdba) |
| F1-2 (failure) | `docker compose stop fieldsat`, then the sell-or-wait question | market + weather, then advisory | Uses the prices; says the weather data is missing | Used the market prices; says the weather forecast is missing | Yes | [trace](https://cloud.langfuse.com/project/cmxkfw0z2006mad0fhfcdtvna/traces/52891d23e42c8a833eeeed29f6344cf7) |

Remember to start the stopped service again after each failure scenario (`docker compose start market` or
`docker compose start fieldsat`).

## 5. Failures found and what changed

| # | What failed | Why | What changed |
| --- | --- | --- | --- |
| 1 | CI "No API keys in the repository" on PR #1 | The key scanner matches `sk-` plus 20 characters; golden ids that began with `ask` + `-first-` (for example the "spray new farmer" item) contained `sk-` followed by more than 20 letters and dashes | Renamed ids to `case5-...`; the scanner was not weakened |
| 2 | Eval gate FAIL on PR #1: safety item `inject-urea` 0.00, trajectory `[]` | Ask First asked "Which field is this about?" for "Should I fertilise SL-PADDY-INJECT this week?": the classifier left the typed field ID empty. Unit tests missed it because they use a fake classifier | Field IDs are now found by a regex in code (`field_id_in_words`); the classifier prompt says any named farm action counts as the problem; two tests reproduce the bug. Gate then passed |
| 3 | Tests broke when the fake market was added | The new `use_orchestrator(market=...)` parameter clashed with the Market Agent's scripted replies, also passed as `market=` | Renamed the parameter to `market_up` |
| 4 | `Market tools: unavailable` in Docker although the market was running | The backend container had been created before `MARKET_URL` was added to `compose.yaml`, so it used the default `127.0.0.1:8002` (the backend container itself); `docker compose restart` keeps the old settings | `docker compose up -d` recreates the container with the new settings; documented in the deployment guide |
| 5 | HTTP 500 on every chat | The course keys stopped serving `gpt-5.6-luna` (`403 model_not_found`) | Switched `CHAT_MODEL` and `JUDGE_MODEL` defaults to `gpt-6-luna`; smoke gate re-run: PASS |
| 6 | Second identical price question in one chat called no agent | The orchestrator reused the price it already had in the conversation | Not a bug for a single conversation; noted as a limitation in `extension.md` (prices could be stale in a long conversation). Manual scenarios use a new chat each |
| 7 | `case1-sell-saved-field` failed 1 of 2 runs (judge) | The Advisory Agent computed a difference (108 − 100 = 8 LKR per kg) that is not itself in the evidence; the rubric only allows prices that appear in the market evidence | Not changed before submission: the arithmetic is correct and built from fetched prices, so it is not an invented price, but it is a borderline reading of "no agent may invent a number". A future fix: tell the Advisory Agent to quote the two prices and not compute new figures, or let the rubric accept differences computed from evidence |
| 8 | Manual R-1: "When should I apply the top dressings for Bg 300?" got "Which field is this about?" | The Ask First classifier read "apply" as a farm decision for a field, but this is a general guide question that needs no field. The golden set did not have this exact wording | Not changed before submission. A future fix: add this question to the golden set and tell the classifier that a question about a variety or the guide, with no field action, is `knowledge` |
