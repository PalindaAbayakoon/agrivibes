# Architecture of the extended AgriVibe

Four services run in one Docker Compose network. Only the frontend is published (port 7860); the backend, FieldSat
and the new market server are reachable inside the Compose network only. New parts from the extension cases are
marked **(Case 5)** and **(Case 1)**.

```mermaid
flowchart TB
    F([Farmer]) -->|question| UI["Gradio frontend<br/>port 7860, the only public port"]
    UI -->|HTTP /chat| G

    subgraph BE["Backend (FastAPI), private"]
        G["Guardrails<br/>moderation, PII, call limits"] --> AF{"Ask First (Case 5)<br/>detail missing and<br/>fewer than 2 asked?"}
        AF -->|"yes: one short question,<br/>status needs_clarification"| UI
        AF -->|no| ORC[Orchestrator agent]
        ORC <--> MEM[("Central memory<br/>requirements, findings,<br/>saved field")]
        ORC -->|ask_weather_agent| WX[Weather Agent]
        ORC -->|ask_farm_context_agent| FC[Farm Context Agent]
        ORC -->|ask_knowledge_agent| KN["Agri Knowledge Agent<br/>(FieldOracle)"]
        ORC -->|"ask_market_agent (Case 1)"| MK["Market Agent (Case 1)"]
        ORC -->|ask_advisory_agent| ADV[Advisory Agent]
    end

    WX -->|MCP| FS["FieldSat MCP server<br/>private, port 8001"]
    FC -->|MCP| FS
    FS --> OM[Open-Meteo]
    FS --> COP[Copernicus Sentinel-2]
    KN -->|search + rerank| PC[("Pinecone index")]
    MK -->|MCP| MS["Market MCP server (Case 1)<br/>private, port 8002<br/>made-up prices CSV"]
    ORC -->|answer, status| UI
    BE -.->|one trace per turn| LF[Langfuse]
```

## How one turn flows

1. The farmer's message reaches `/chat`. The guardrails run first (moderation, phone number redaction, call limits).
2. **Ask First (Case 5)** classifies the message. If a decision has no field or problem, or a field question has no
   field, it replies with one short question and the turn ends: no specialist runs.
3. Otherwise the orchestrator routes by question type:

   | Question | Specialists |
   | --- | --- |
   | Knowledge | Knowledge |
   | Price **(Case 1)** | Market |
   | Field state | Farm Context + Weather |
   | Decision | Farm Context + Weather + Knowledge, then Advisory |
   | Sell or wait **(Case 1)** | Market + Weather, then Advisory |

4. Each specialist saves a finding (summary + data) in central memory. Empty data means it failed, and the answer
   says what is missing.
5. The response carries `answer`, `tools_called`, `requirements`, `findings`, `guardrails`, `status` and a
   `trace_id`. Langfuse records the whole turn as one trace.

## What happens when a service is down

| Service down | Effect |
| --- | --- |
| Market server | Backend still starts; price questions say "price information is unavailable"; everything else works |
| FieldSat | Backend does not start (FieldSat is required, as in the baseline) |
| Pinecone | Knowledge Agent reports a failure; the answer says the documents could not be searched |
| Langfuse | The app keeps working; traces are not recorded |
