from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, AgentState
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import ToolMessage
from pydantic import BaseModel

from agrivibe.agents.market.prompts import SYSTEM_PROMPT
from agrivibe.core.mcp import FieldSat


class MarketReport(BaseModel):
    """The Market Agent's answer, found under `structured_response`."""

    summary: str  # the agent's last message, in its own words
    data: dict[str, Any]  # every price the tools returned, one key per price. Empty if every call failed.


def price_entries(reply: dict[str, Any]) -> dict[str, Any]:
    """One market tool reply as flat entries: {"nadu_2026-11-30_lkr_per_kg": 106.0} or {"nadu_guaranteed_lkr_per_kg": 100.0}.

    Flat keys keep every price when the agent fetches several weeks, and the frontend can show each one.
    """
    variety = str(reply.get("variety", "")).lower()
    if "week_start" in reply:
        return {f"{variety}_{reply['week_start']}_lkr_per_kg": reply["price_lkr_per_kg"], "note": reply.get("note")}
    if "guaranteed_price_lkr_per_kg" in reply:
        return {f"{variety}_guaranteed_lkr_per_kg": reply["guaranteed_price_lkr_per_kg"], "note": reply.get("note")}
    return {}


class MarketReportMiddleware(AgentMiddleware):
    """Builds the MarketReport once the agent has finished: the numbers come from the tools, never the model."""

    def after_agent(self, state: AgentState, runtime) -> dict:
        data: dict[str, Any] = {}
        for message in state["messages"]:
            if isinstance(message, ToolMessage) and message.artifact and message.status != "error":
                data.update(price_entries(message.artifact["structured_content"]))
        return {"structured_response": MarketReport(summary=state["messages"][-1].text, data=data)}


def build_market_agent(model: BaseChatModel, market: FieldSat, guardrails=()):
    """Builds the Market Agent (Case 1): paddy prices from the market MCP server.

    Args:
        model: The chat model that reads the prices and writes the summary.
        market: The market server's tools and instructions, loaded at startup like FieldSat's.
        guardrails: Middleware around the market calls, such as the tool-output fence and error counter.

    Returns:
        A compiled agent graph. Run it with `ainvoke`. The result holds a `MarketReport`
        under `structured_response`.
    """
    return create_agent(
        model,
        tools=market.tools,
        system_prompt=market.prompt(SYSTEM_PROMPT),
        middleware=[*guardrails, MarketReportMiddleware()],
        name="market_agent",
    )