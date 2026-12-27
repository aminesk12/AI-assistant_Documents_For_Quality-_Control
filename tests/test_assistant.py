"""The whole path on a real database. Only the two AI models are replaced."""
import pytest
from conftest import GUIDE, archive
from fastapi.testclient import TestClient

from assistant import agent, api, evaluate, guides, models, pipeline, store

KEY = "Le propriétaire peut-il garder un double des clés du logement ?"


@pytest.fixture
def published(db, embedded):
    version = store.add_version(db, guides.load(archive(), topics=[]))
    store.close_version(db, version, {"correct_answers": 0.9, "right_guide_found": 1.0}, [])
    return version


def script(monkeypatch, *answers):
    """Make the chat model give these answers in turn, and return what it was asked."""
    asked, left = [], list(answers)

    def chat(messages):
        asked.append(messages)
        return left.pop(0)
    monkeypatch.setattr(models, "chat", chat)
    return asked


def test_search_finds_the_right_guide(db, published):
    assert store.search(db, published, KEY)[0]["guide_id"] == "F12244"
    assert store.search(db, published, "payer le dernier mois de loyer")[0]["guide_id"] == "F31629"


def test_odd_questions_do_not_break_the_search(db, published):
    for text in ("???", "' OR 1=1; --", "a & | ! ( b", "le la les"):
        assert isinstance(store.search(db, published, text), list)


def test_answer_with_its_source(db, published, monkeypatch):
    asked = script(monkeypatch, "Oui, il peut conserver un double [1].")
    state = agent.build(db, published).invoke({"question": KEY})
    assert state["outcome"] == "answered" and len(asked) == 1
    assert [s["url"][-6:] for s in agent.sources(state)] == ["F12244"]


def test_an_invented_number_is_corrected(db, published, monkeypatch):
    asked = script(monkeypatch, "Oui, sous 72 heures [1].", "Oui, il peut conserver un double [1].")
    state = agent.build(db, published).invoke({"question": KEY})
    assert state["outcome"] == "answered" and "72" not in state["answer"]
    assert "72" in asked[1][-1]["content"]


def test_two_bad_answers_are_never_shown(db, published, monkeypatch):
    script(monkeypatch, "Oui, sous 72 heures [1].", "Oui, sous 48 heures [1].")
    state = agent.build(db, published).invoke({"question": KEY})
    assert state["outcome"] == "unsure" and "48" not in state["answer"]
    assert agent.sources(state)  # the official pages are still offered


def test_unrelated_question_never_reaches_the_model(db, published, monkeypatch):
    asked = script(monkeypatch)
    state = agent.build(db, published).invoke({"question": "Quelle est la capitale australienne ?"})
    assert state["outcome"] == "refused" and asked == []


def test_only_new_passages_are_computed(db, published, embedded):
    embedded.clear()
    extra = {"F9": GUIDE.format(id="F9", title="Caution", text="Une phrase nouvelle, assez longue pour être gardée ici.")}
    store.add_version(db, guides.load(archive(extra), topics=[]))
    assert len(embedded) == 1 and "phrase nouvelle" in embedded[0]


def test_a_rejected_version_changes_nothing_for_users(db, published):
    bad = store.add_version(db, guides.load(archive(), topics=[])[:1])
    store.close_version(db, bad, {}, ["too few guides"])
    assert store.active(db)["id"] == published


def test_rollback(db, published):
    newer = store.add_version(db, guides.load(archive(), topics=[]))
    store.close_version(db, newer, {}, [])
    assert store.active(db)["id"] == newer
    assert store.rollback(db) == published == store.active(db)["id"]


def test_refresh_publishes_or_refuses(db, embedded, monkeypatch):
    items = [{"question": KEY, "guides": ["F12244"], "expected": "oui", "in_guide": "peut conserver un double"},
             {"question": "Quelle est la capitale australienne ?", "refuse": True}]
    monkeypatch.setattr(evaluate, "load", lambda: items)
    monkeypatch.setattr(guides, "download", lambda: archive())
    monkeypatch.setattr(guides.config, "TOPICS", ["N289"])
    monkeypatch.setattr(models, "chat", lambda messages: "Oui, il peut conserver un double [1].")
    pipeline.build()
    assert pipeline.evaluate() is True
    good = store.active(db)["id"]

    monkeypatch.setattr(models, "chat", lambda messages: "Non, c'est interdit [1].")  # a model that got worse
    pipeline.build()
    assert pipeline.evaluate() is False
    assert store.active(db)["id"] == good


def test_a_badly_damaged_version_is_refused_not_a_crash(db, published, monkeypatch):
    items = [{"question": KEY, "guides": ["F12244"], "expected": "oui", "in_guide": "a sentence that disappeared"}]
    monkeypatch.setattr(evaluate, "load", lambda: items)
    broken = store.add_version(db, guides.load(archive(), topics=[]))
    metrics, problems = evaluate.evaluate(db, broken)
    assert metrics == {"outdated_questions": 1.0} and "loading is broken" in problems[0]


def test_api(db, published, monkeypatch):
    script(monkeypatch, "Oui, il peut conserver un double [1].")
    with TestClient(api.app) as client:
        assert client.get("/health").json()["version"] == published
        answer = client.post("/questions", json={"question": KEY}).json()
        assert answer["outcome"] == "answered" and answer["sources"][0]["number"] == 1
        assert client.post(f"/questions/{answer['id']}/opinion", json={"helpful": True}).status_code == 204
        assert client.post("/questions/999/opinion", json={"helpful": True}).status_code == 404
        assert client.post("/questions", json={"question": "a"}).status_code == 422
        assert 'assistant_answers_total{outcome="answered"} 1.0' in client.get("/metrics").text
    assert "question" not in {c.name for c in db.execute("SELECT * FROM questions").description}


def test_api_before_the_first_version(db):
    with TestClient(api.app) as client:
        assert client.get("/health").status_code == 503
        assert client.post("/questions", json={"question": KEY}).status_code == 503
