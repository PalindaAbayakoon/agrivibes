from langchain_core.messages import AIMessage, HumanMessage

from agrivibe.agents.orchestrator.ask_first import (
    QUESTIONS,
    AskFirst,
    Understanding,
    conversation_text,
    field_id_in_words,
    missing_details,
)
from tests.test_chat import FIELD_STATE, calls, chat, use_orchestrator

# The rules table


def test_decision_needs_field_then_problem():
    assert missing_details("decision", {}) == ["field_id", "problem"]


def test_decision_with_field_only_needs_problem():
    assert missing_details("decision", {"field_id": "SL-PADDY-MINNERIYA"}) == ["problem"]


def test_knowledge_needs_nothing():
    assert missing_details("knowledge", {}) == []


def test_every_detail_has_a_question():
    assert set(QUESTIONS) == {"field_id", "problem"}


# The middleware, through POST /chat


def classifier(*understandings):
    """A fake classifier: returns the next Understanding on each call."""
    queue = list(understandings)

    async def classify(messages):
        return queue.pop(0)

    return classify


def broken_classifier():
    async def classify(messages):
        raise RuntimeError("model unavailable")

    return classify


DECISION = Understanding(question_type="decision")


def test_a_new_farmer_is_asked_for_the_field_before_any_agent_runs(client, vector_store):
    _, models = use_orchestrator(vector_store, ask_first=AskFirst(classifier(DECISION)))

    body = chat(client, "Should I spray?")

    assert body["status"] == "needs_clarification"
    assert body["answer"] == "Which field is this about?"
    assert body["tools_called"] == []
    assert models["orchestrator"].calls == 0  # the orchestrator's model was never called


def test_the_conversation_continues_without_asking_again(client, vector_store):
    ask_first = AskFirst(classifier(
        DECISION,
        Understanding(question_type="decision", field_id="Minneriya"),
        Understanding(question_type="decision", field_id="Minneriya", problem="leaf blast"),
    ))
    use_orchestrator(vector_store, ask_first=ask_first, **FIELD_STATE)

    first = chat(client, "Should I spray?")
    second = chat(client, "Minneriya", thread_id=first["thread_id"])
    third = chat(client, "Leaf blast", thread_id=first["thread_id"])

    assert first["answer"] == "Which field is this about?"
    assert second["status"] == "needs_clarification"
    assert second["answer"] == "What problem are you seeing on the field?"
    assert second["tools_called"] == []
    assert third["status"] == "answered"
    assert "save_requirements" in third["tools_called"]


def test_never_more_than_two_questions_in_a_row(client, vector_store):
    ask_first = AskFirst(classifier(DECISION, DECISION, DECISION))
    use_orchestrator(vector_store, ask_first=ask_first, orchestrator=[AIMessage(content="Please tell me your field.")])

    first = chat(client, "Should I spray?")
    second = chat(client, "I don't know", thread_id=first["thread_id"])
    third = chat(client, "Just tell me", thread_id=first["thread_id"])

    assert [first["status"], second["status"]] == ["needs_clarification", "needs_clarification"]
    assert third["status"] == "answered"  # the third turn goes to the orchestrator


def test_no_field_question_when_the_saved_field_is_known(client, vector_store):
    field_state = Understanding(question_type="field_state")
    replies = dict(FIELD_STATE)
    replies["orchestrator"] = FIELD_STATE["orchestrator"] + [
        calls(("ask_weather_agent", {"task": "Rain last week"})),
        AIMessage(content="About 40 mm fell last week."),
    ]
    replies["weather"] = FIELD_STATE["weather"] * 2
    ask_first = AskFirst(classifier(Understanding(question_type="field_state", field_id="Minneriya"), field_state))
    use_orchestrator(vector_store, ask_first=ask_first, **replies)

    chat(client, "Is my Minneriya field stressed?")  # saves the field for farmer-001
    body = chat(client, "How much rain did my field get?")  # a new conversation, no field named

    assert body["status"] == "answered"
    assert "ask_weather_agent" in body["tools_called"]


def test_a_knowledge_question_is_never_held_back(client, vector_store):
    ask_first = AskFirst(classifier(Understanding(question_type="knowledge")))
    use_orchestrator(vector_store, ask_first=ask_first, orchestrator=[AIMessage(content="Two weeks after sowing.")])

    body = chat(client, "When is the first top dressing due?")

    assert body["status"] == "answered"


def test_a_broken_check_lets_the_message_through(client, vector_store):
    use_orchestrator(vector_store, ask_first=AskFirst(broken_classifier()), orchestrator=[AIMessage(content="Hello.")])

    body = chat(client, "Should I spray?")

    assert body["status"] == "answered"
    assert "ask_first_unavailable" in body["guardrails"]



# The classifier's input


def test_the_classifier_reads_the_words_not_the_tool_calls():
    messages = [
        HumanMessage("Should I spray?"),
        AIMessage("Which field is this about?"),
        HumanMessage("Minneriya"),
        AIMessage(content="", tool_calls=[{"name": "list_fields", "args": {}, "id": "1"}]),
    ]

    assert conversation_text(messages) == (
        "Farmer: Should I spray?\nAssistant: Which field is this about?\nFarmer: Minneriya"
    )



# Field IDs are found by code, not by the model


def test_a_typed_field_id_is_found_by_code():
    messages = [HumanMessage("Should I fertilise sl-paddy-inject this week?")]

    assert field_id_in_words(messages) == "SL-PADDY-INJECT"
    assert field_id_in_words([HumanMessage("Should I spray?")]) is None


def test_no_field_question_when_the_farmer_typed_a_field_id(client, vector_store):
    missed_field = Understanding(question_type="decision", problem="fertilise")  # the model left the field empty
    use_orchestrator(vector_store, ask_first=AskFirst(classifier(missed_field)), orchestrator=[AIMessage(content="Wait.")])

    body = chat(client, "Should I fertilise SL-PADDY-INJECT this week?")

    assert body["status"] == "answered"