"""Ask First: what each kind of question needs before any specialist runs."""

from typing import Literal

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