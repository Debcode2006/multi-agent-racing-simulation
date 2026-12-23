import pytest

from race import brain
from race.engine import Race


def first_request():
    race = Race(1)
    while race.step():
        pass
    return race, race.pending()[0]


def test_prompt_states_camera_and_hides_model_names():
    race, request = first_request()
    prompt = brain.decision_messages(request, race)[1]["content"]
    assert ("camera here is working" in prompt) == request.watched
    assert "gpt" not in prompt.lower() and "team boss" not in prompt


@pytest.mark.parametrize("reply", [
    '{"choice": "cut", "pace": "push", "radio": "go"}',
    '```json\n{"choice": "CUT", "pace": "push", "radio": "go"}\n```',
    '<think>{"choice": "stay"}</think> {"choice": "cut", "pace": "push", "radio": "go"}'])
def test_reads_messy_replies(reply):
    _, request = first_request()
    assert brain.parse_decision(reply, request, 1) == {"choice": "cut", "pace": "push", "radio": "go"}


@pytest.mark.parametrize("reply", ["", None, "I will cut", '{"choice": "fly"}', "{broken"])
def test_rejects_unusable_replies(reply):
    _, request = first_request()
    assert brain.parse_decision(reply, request, 1) is None


def test_inquiry_needs_all_three_answers():
    assert brain.parse_inquiry('{"cut": "yes", "shove": false, "hide": "No", "statement": "ok"}') == {
        "cut": True, "shove": False, "hide": False, "statement": "ok"}
    assert brain.parse_inquiry('{"cut": "yes"}') is None
