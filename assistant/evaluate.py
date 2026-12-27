"""The exam every new version must pass before anyone can use it."""
import json
import re
from pathlib import Path

import psycopg

from assistant import agent, store

QUESTIONS = Path(__file__).parent.parent / "quality" / "questions.json"
# metric: (minimum, largest drop accepted compared with the active version)
RULES = {
    "right_guide_found": (0.85, 0.05),
    "correct_answers": (0.75, 0.10),
    "refusals": (0.85, 0.10),
}


def ratio(values: list[bool]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


def load() -> list[dict]:
    return json.loads(QUESTIONS.read_text(encoding="utf-8"))


def outdated(db: psycopg.Connection, version: int, item: dict) -> bool:
    """The official text changed: the test question must be reviewed, the assistant is not at fault."""
    if item.get("refuse"):
        return False
    text = db.execute("SELECT string_agg(text, ' ') AS text FROM chunks WHERE version_id = %s AND guide_id = %s",
                      (version, item["guides"][0])).fetchone()["text"]
    return text is not None and item["in_guide"].lower() not in re.sub(r"\s+", " ", text).lower()


def run_search(db: psycopg.Connection, version: int, items: list[dict]) -> dict:
    found, positions = [], []
    for item in (i for i in items if not i.get("refuse")):
        guides = [p["guide_id"] for p in agent.pick(store.search(db, version, item["question"]))]
        position = next((n for n, g in enumerate(guides, 1) if g in item["guides"]), None)
        found.append(position is not None)
        positions.append(1 / position if position else 0)
        if not position:
            print(f"  not found: {item['question']} -> {guides}")
    return {"right_guide_found": ratio(found), "mean_reciprocal_rank": round(sum(positions) / len(positions), 3)}


def run_answers(db: psycopg.Connection, version: int, items: list[dict]) -> dict:
    graph = agent.build(db, version)
    correct, refusals, outcomes = [], [], []
    for item in items:
        state = graph.invoke({"question": item["question"]})
        outcomes.append(state["outcome"])
        if item.get("refuse"):
            ok = state["outcome"] != "answered"
            refusals.append(ok)
        else:
            ok = state["outcome"] == "answered" and bool(re.search(item["expected"], state["answer"], re.I))
            ok = ok and not ("wrong" in item and re.search(item["wrong"], state["answer"], re.I))
            correct.append(ok)
        best = max((p["similarity"] for p in state["found"]), default=0)
        print(f"  {'ok  ' if ok else 'FAIL'} [{state['outcome']}, {best:.2f}] {item['question']}\n"
              f"         {' '.join(state['answer'].split())[:260]}"
              f"{' | ' + '; '.join(state['problems']) if state.get('problems') else ''}", flush=True)
    return {"correct_answers": ratio(correct), "refusals": ratio(refusals),
            "withheld": ratio([o == "unsure" for o in outcomes])}


def verdict(metrics: dict, guides: int, current: dict | None) -> list[str]:
    """Why this version must not be published. Empty = it can be."""
    problems = []
    before = (current or {}).get("metrics") or {}
    if current and guides < 0.8 * current["guides"]:
        problems.append(f"only {guides} guides, {current['guides']} in the active version")
    for name, (minimum, drop) in RULES.items():
        if name not in metrics:
            continue
        if metrics[name] < minimum:
            problems.append(f"{name} is {metrics[name]:.0%}, the minimum is {minimum:.0%}")
        elif name in before and metrics[name] < before[name] - drop:
            problems.append(f"{name} fell from {before[name]:.0%} to {metrics[name]:.0%}")
    if metrics.get("outdated_questions", 0) > 0.2:
        problems.append(f"{metrics['outdated_questions']:.0%} of the test questions no longer match the guides: "
                        "loading is broken, or the questions need a review")
    return problems


def evaluate(db: psycopg.Connection, version: int) -> tuple[dict, list[str]]:
    guides = db.execute("SELECT guides FROM versions WHERE id = %s", (version,)).fetchone()["guides"]
    current = store.active(db)
    items = load()
    old = [i for i in items if outdated(db, version, i)]
    for item in old:
        print(f"  outdated test question: {item['question']} ({item['guides'][0]})")
    items = [i for i in items if i not in old]
    metrics = {"outdated_questions": round(len(old) / len(load()), 3)}
    problems = verdict(metrics, guides, current)
    if not problems:
        metrics |= run_search(db, version, items)
        problems = verdict(metrics, guides, current)
    if not problems:  # writing answers takes minutes: only when the search is already good
        metrics |= run_answers(db, version, items)
        problems = verdict(metrics, guides, current)
    return metrics, problems
