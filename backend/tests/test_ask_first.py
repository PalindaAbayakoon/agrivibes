from agrivibe.agents.orchestrator.ask_first import QUESTIONS, missing_details


def test_decision_needs_field_then_problem():
    assert missing_details("decision", {}) == ["field_id", "problem"]


def test_decision_with_field_only_needs_problem():
    assert missing_details("decision", {"field_id": "SL-PADDY-MINNERIYA"}) == ["problem"]


def test_knowledge_needs_nothing():
    assert missing_details("knowledge", {}) == []


def test_every_detail_has_a_question():
    assert set(QUESTIONS) == {"field_id", "problem"}