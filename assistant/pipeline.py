"""Commands: python -m assistant.pipeline refresh | build | evaluate | status | rollback | sabotage"""
import argparse
import random
from dataclasses import replace

from assistant import evaluate as exam
from assistant import guides, models, store


def build(damage: bool = False) -> int:
    models.ensure()
    chunks = guides.load(guides.download())
    if damage:
        # A realistic bug: every passage links to the page of another guide
        pages = [(c.guide_id, c.url) for c in chunks]
        random.Random(1).shuffle(pages)
        chunks = [replace(c, guide_id=g, url=u) for c, (g, u) in zip(chunks, pages, strict=True)]
    with store.connect() as db:
        version = store.add_version(db, chunks)
    print(f"version {version} is a candidate: {len({c.guide_id for c in chunks})} guides")
    return version


def evaluate() -> bool:
    """Judge the newest candidate, then publish or reject it."""
    with store.connect() as db:
        row = db.execute("SELECT max(id) AS id FROM versions WHERE status = 'candidate'").fetchone()
        if row["id"] is None:
            raise SystemExit("no candidate to evaluate")
        metrics, problems = exam.evaluate(db, row["id"])
        store.close_version(db, row["id"], metrics, problems)
    print("\n".join(f"{k:<22}{v:.0%}" if v <= 1 else f"{k:<22}{v}" for k, v in metrics.items()))
    print(f"version {row['id']} REJECTED: " + "; ".join(problems) if problems else f"version {row['id']} is now active")
    return not problems


def status() -> None:
    with store.connect() as db:
        for v in db.execute("SELECT * FROM versions ORDER BY id"):
            print(f"{v['id']:>3}  {v['status']:<9}  {v['created_at']:%Y-%m-%d %H:%M}  {v['guides']} guides  "
                  f"{v['metrics'] or ''}  {'; '.join(v['problems'] or [])}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["refresh", "build", "evaluate", "status", "rollback", "sabotage"])
    command = p.parse_args().command
    store.migrate()
    if command == "status":
        status()
    elif command == "rollback":
        with store.connect() as db:
            previous = store.rollback(db)
        raise SystemExit(0 if previous and not print(f"version {previous} is active again") else "nothing to go back to")
    elif command == "build":
        build()
    elif command == "evaluate":
        raise SystemExit(0 if evaluate() else 1)
    else:  # refresh, or its damaged twin that must be refused
        build(damage=command == "sabotage")
        raise SystemExit(0 if evaluate() else 1)


if __name__ == "__main__":
    main()
