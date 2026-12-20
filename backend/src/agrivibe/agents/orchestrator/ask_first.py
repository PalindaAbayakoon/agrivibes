"""Ask First: what each kind of question needs before any specialist runs."""

import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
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

# A registered field ID, such as SL-PADDY-MINNERIYA. Found by code, so a field named by its ID is never missed.
FIELD_ID = re.compile(r"\bSL-PADDY-[A-Z0-9-]+", re.IGNORECASE)

class Understanding(BaseModel):
    """What the farmer's latest message is asking, and the details already given in the conversation."""

    question_type: QuestionType = Field(description="decision, field_state, knowledge or other.")
    field_id: str | None = Field(default=None, description="The field the farmer named, as they wrote it. None if no field.")
    problem: str | None = Field(default=None, description="The problem or decision the farmer described. None if not said.")


def field_id_in_words(messages: list[BaseMessage]) -> str | None:
    """A field ID the farmer typed in this conversation, newest first. None if they typed none."""
    for message in reversed(messages):
        if isinstance(message, HumanMessage) and (match := FIELD_ID.search(message.text)):
            return match.group(0).upper()
    return None


def known_field(state: AgentState, runtime) -> str | None:
    """The field already known without asking: an ID the farmer typed, this thread's requirements,
    or the farmer's saved field."""
    typed = field_id_in_words(state["messages"])
    if typed:
        return typed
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

    

CLASSIFY_PROMPT = """You read a conversation between a paddy farmer in Sri Lanka and an advisory assistant. \
Describe the farmer's latest request.

question_type:
- decision: the farmer asks whether or when to do something on their field, such as spray, fertilise, \
irrigate, harvest or sell.
- field_state: the farmer asks how their field is doing now, such as its health, stress or the rain on it.
- knowledge: a general question that guides, policies or market prices answer, such as rates, varieties, \
schedules, subsidies or the price of a rice variety.
- other: greetings, thanks and anything else.

field_id: the field the farmer has named anywhere in the conversation, as they wrote it (for example \
"Minneriya"). Leave it empty if they named no field.

problem: what the farmer wants to decide or the problem they see, if they said it anywhere in the \
conversation. Any farm action they ask about is a problem in itself, in any wording: "fertilise", "apply \
fertiliser", "apply urea", "top dressing", "irrigate", "harvest", "sell". So is a pest, disease or symptom: \
"leaf blast", "yellow leaves", "brown planthopper". Only spraying or treating with no reason given is not: \
"Should I spray?" leaves it empty, "Should I spray fungicide?" does not. Leave it empty if they have not said.

A short reply such as "Minneriya" or "leaf blast" answers the assistant's last question."""


def conversation_text(messages: list[BaseMessage], last: int = 8) -> str:
    """The farmer's and the assistant's words, oldest first, without tool calls."""
    lines = []
    for message in messages:
        if isinstance(message, HumanMessage):
            lines.append(f"Farmer: {message.text}")
        elif isinstance(message, AIMessage) and message.text:
            lines.append(f"Assistant: {message.text}")
    return "\n".join(lines[-last:])


def make_classifier(model: BaseChatModel) -> Callable[[list[BaseMessage]], Awaitable[Understanding]]:
    """Wraps a chat model as the classifier AskFirst needs: it fills in an Understanding."""
    structured = model.with_structured_output(Understanding)

    async def classify(messages: list[BaseMessage]) -> Understanding:
        result = await structured.ainvoke([SystemMessage(CLASSIFY_PROMPT), HumanMessage(conversation_text(messages))])
        return Understanding.model_validate(result)

    return classify