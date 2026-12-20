import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from market.data import load_guaranteed, load_prices
from market.server import create_server


def test_the_data_file_has_two_varieties_and_six_weeks():
    prices = load_prices()

    assert len(prices) == 12
    assert {row.variety for row in prices} == {"Nadu", "Samba"}
    assert len(load_guaranteed()) == 2


async def test_latest_and_last_week_price():
    async with Client(create_server()) as client:
        latest = (await client.call_tool("get_price", {"variety": "Nadu rice"})).structured_content
        last_week = (await client.call_tool("get_price", {"variety": "nadu", "weeks_ago": 1})).structured_content

    assert latest["week_start"] == "2026-12-07"
    assert latest["price_lkr_per_kg"] == 108
    assert last_week["week_start"] == "2026-11-30"
    assert last_week["price_lkr_per_kg"] == 106
    assert latest["unit"] == "LKR per kg of paddy"
    assert "Made-up" in latest["note"]


async def test_guaranteed_price():
    async with Client(create_server()) as client:
        result = (await client.call_tool("get_guaranteed_price", {"variety": "Samba"})).structured_content

    assert result["guaranteed_price_lkr_per_kg"] == 120
    assert result["season"] == "2026/27 Maha"


async def test_unknown_variety_and_week_are_clear_errors():
    async with Client(create_server()) as client:
        with pytest.raises(ToolError, match="UNKNOWN_VARIETY"):
            await client.call_tool("get_price", {"variety": "Basmati"})
        with pytest.raises(ToolError, match="WEEK_OUT_OF_RANGE"):
            await client.call_tool("get_price", {"variety": "Nadu", "weeks_ago": 6})