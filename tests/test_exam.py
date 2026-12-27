import json
import re

from assistant.evaluate import QUESTIONS, verdict

GOOD = {"right_guide_found": 0.95, "correct_answers": 0.9, "refusals": 1.0, "outdated_questions": 0.0}
CURRENT = {"guides": 200, "metrics": GOOD}


def test_a_good_version_passes():
    assert verdict(GOOD, 200, None) == []
    assert verdict(GOOD, 198, CURRENT) == []


def test_a_weak_version_is_refused():
    assert "minimum" in verdict({**GOOD, "right_guide_found": 0.5}, 200, None)[0]


def test_a_version_worse_than_the_active_one_is_refused():
    # above the minimum, but a clear step back
    assert "fell from 95% to 86%" in verdict({**GOOD, "right_guide_found": 0.86}, 200, CURRENT)[0]


def test_missing_guides_are_noticed():
    assert "only 90 guides" in verdict(GOOD, 90, CURRENT)[0]


def test_outdated_questions_ask_for_a_review():
    assert "review" in verdict({**GOOD, "outdated_questions": 0.3}, 200, CURRENT)[0]


def test_question_file_is_well_formed():
    items = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    assert len({i["question"] for i in items}) == len(items) >= 25
    for item in items:
        assert item.get("refuse") or (item["guides"] and item["in_guide"] and re.compile(item["expected"]))
