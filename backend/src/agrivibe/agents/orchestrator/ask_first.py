"""Ask First: what each kind of question needs before any specialist runs."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langchain_core.messages import AIMessage, BaseMessage
from pydantic import BaseModel, Field

from agrivibe.core.guardrails import record

logger = logging.getLogger(__name__)

QuestionType = Literal["decision", "field_state", "knowledge", "other"]

# What each question type needs before the orchestrator may call a specialist.
NEEDS: dict[str, list[str]] = {
    "decision": ["field_id", "problem"],
    "field_state": ["field_id"],
    "knowledge": [],
    "other": [],
}

# One short question for each missing detail.
QUESTIONS = {
    "field_id": "Which field is this about?",
    "problem": "What problem are you seeing on the field?",
}


def missing_details(question_type: str, known: dict[str, str | None]) -> list[str]:
    """Returns the details this question needs that are not known yet, in the order to ask them."""
    return [detail for detail in NEEDS.get(question_type, []) if not known.get(detail)]


MAX_QUESTIONS = 2  # never more than two questions in a row


class Understanding(BaseModel):
    """What the farmer's latest message is asking, and the details already given in the conversation."""

    question_type: QuestionType = Field(description="decision, field_state, knowledge or other.")
    field_id: str | None = Field(default=None, description="The field the farmer named, as they wrote it. None if no field.")
    problem: str | None = Field(default=None, description="The problem or decision the farmer described. None if not said.")


def known_field(state: AgentState, runtime) -> str | None:
    """The field already known without asking: this thread's requirements, or the farmer's saved field."""
    requirements = state.get("requirements")
    if requirements:
        return requirements["field_id"]
    if runtime.store is None:
        return None
    saved = runtime.store.get(("farmers", runtime.context.user_id), "farm")
    return saved.value["field_id"] if saved else None


class AskFirst(AgentMiddleware):
    """Asks one short question, before any agent runs, when a detail the question needs is missing.

    Args:
        classify: Reads the conversation and returns an Understanding. A model in the app; a fake in tests.
    """

    def __init__(self, classify: Callable[[list[BaseMessage]], Awaitable[Understanding]]):
        super().__init__()
        self.classify = classify

    @hook_config(can_jump_to=["end"])
    async def abefore_agent(self, state: AgentState, runtime) -> dict[str, Any] | None:
        try:
            understanding = await self.classify(state["messages"])
        except Exception as error:  # noqa: BLE001 - fail open: a broken check must not stop the chat
            logger.warning("ask-first check failed, message let through: %s", error)
            record("ask_first_unavailable", str(error))
            return {"clarifications": 0}
        known = {"field_id": understanding.field_id or known_field(state, runtime), "problem": understanding.problem}
        missing = missing_details(understanding.question_type, known)
        asked = state.get("clarifications", 0)
        if missing and asked < MAX_QUESTIONS:
            return {
                "messages": [AIMessage(content=QUESTIONS[missing[0]])],
                "status": "needs_clarification",
                "clarifications": asked + 1,
                "jump_to": "end",
            }
        return {"clarifications": 0}