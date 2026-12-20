"""Case 1: the Market Agent, its tool for the orchestrator, and what happens when the market server is down."""

import asyncio

from langchain_core.messages import AIMessage

from agrivibe.core.mcp import load_market
from tests.test_chat import calls, chat, use_orchestrator

PRICE_ROUND = {
    "orchestrator": [
        calls(("ask_market_agent", {"task": "Nadu price last week"})),
        AIMessage(content="Nadu paddy was 106 LKR per kg in the week of 30 November (made-up data)."),
    ],
    "market": [
        calls(("get_price", {"variety": "Nadu", "weeks_ago": 1})),
        AIMessage(content="Nadu paddy was 106 LKR per kg in the week starting 2026-11-30. Made-up data."),
    ],
}


def test_a_price_question_goes_to_the_market_agent_only(client, vector_store):
    use_orchestrator(vector_store, **PRICE_ROUND)

    body = chat(client, "What was the price of Nadu rice last week?")

    assert body["tools_called"] == ["ask_market_agent"]
    assert body["findings"]["market"]["data"]["nadu_2026-11-30_lkr_per_kg"] == 106.0
    assert "Made-up" in body["findings"]["market"]["data"]["note"]


def test_the_price_in_the_finding_comes_from_the_tool_not_the_model(client, vector_store):
    replies = dict(PRICE_ROUND)
    replies["market"] = [
        calls(("get_price", {"variety": "Nadu", "weeks_ago": 0})),
        AIMessage(content="Nadu is 999 LKR per kg."),  # a model that misreads the number
    ]
    use_orchestrator(vector_store, **replies)

    body = chat(client, "What is the Nadu price now?")

    assert body["findings"]["market"]["data"]["nadu_2026-12-07_lkr_per_kg"] == 108.0


def test_two_weeks_and_the_guaranteed_price_are_all_kept(client, vector_store):
    use_orchestrator(
        vector_store,
        orchestrator=[
            calls(("ask_market_agent", {"task": "Latest Nadu price, the week before, and the guaranteed price"})),
            AIMessage(content="Nadu rose from 106 to 108 LKR per kg; the guaranteed price is 100."),
        ],
        market=[
            calls(("get_price", {"variety": "Nadu", "weeks_ago": 0}),
                  ("get_price", {"variety": "Nadu", "weeks_ago": 1}),
                  ("get_guaranteed_price", {"variety": "Nadu"})),
            AIMessage(content="Nadu: 108 this week, 106 last week, guaranteed 100 LKR per kg."),
        ],
    )

    body = chat(client, "Should I sell my Nadu now?")

    data = body["findings"]["market"]["data"]
    assert data["nadu_2026-12-07_lkr_per_kg"] == 108.0
    assert data["nadu_2026-11-30_lkr_per_kg"] == 106.0
    assert data["nadu_guaranteed_lkr_per_kg"] == 100.0


def test_market_server_down_at_startup_means_prices_are_unavailable(client, vector_store):
    _, models = use_orchestrator(
        vector_store,
        market_up=False,
        orchestrator=[
            calls(("ask_market_agent", {"task": "Nadu price last week"})),
            AIMessage(content="Price information is unavailable right now."),
        ],
    )

    body = chat(client, "What was the price of Nadu rice last week?")

    assert body["findings"]["market"]["data"] == {}
    assert body["findings"]["market"]["summary"].startswith("Price information is unavailable")
    assert models["market"].calls == 0


def test_a_failing_market_tool_leaves_the_finding_empty(client, vector_store):
    replies = dict(PRICE_ROUND)
    replies["market"] = [
        calls(("get_price", {"variety": "Basmati", "weeks_ago": 0})),
        AIMessage(content="There are no prices for Basmati."),
    ]
    use_orchestrator(vector_store, **replies)

    body = chat(client, "What is the Basmati price?")

    assert body["findings"]["market"]["data"] == {}


def test_load_market_returns_none_when_the_server_cannot_be_reached():
    assert asyncio.run(load_market("http://127.0.0.1:9/mcp")) is None