"""Case 1: the Market Agent, its tool for the orchestrator, and what happens when the market server is down."""

import asyncio

from agrivibe.core.mcp import load_market


def test_load_market_returns_none_when_the_server_cannot_be_reached():
    assert asyncio.run(load_market("http://127.0.0.1:9/mcp")) is None