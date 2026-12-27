"""The web page and its API."""
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from assistant import agent, store

ANSWERS = Counter("assistant_answers_total", "Questions, by outcome", ["outcome"])
SECONDS = Histogram("assistant_answer_seconds", "Time to answer", buckets=(1, 2, 5, 10, 20, 40, 80, 160))
FEEDBACK = Counter("assistant_feedback_total", "Opinions of the users", ["helpful"])
QUALITY = Gauge("assistant_quality_ratio", "Exam results of the active version", ["metric"])


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.migrate()
    yield


app = FastAPI(title="Assistant Service-Public", lifespan=lifespan)


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class Opinion(BaseModel):
    helpful: bool


@app.get("/")
def page():
    return FileResponse(Path(__file__).with_name("static") / "index.html")


@app.get("/health")
def health():
    with store.connect() as db:
        version = store.active(db)
    if not version:
        return JSONResponse({"status": "no version published yet"}, 503)
    return {"status": "ok", "version": version["id"], "guides": version["guides"], "exam": version["metrics"],
            "published": version["created_at"]}


@app.post("/questions")
def ask(body: Question):
    started = time.monotonic()
    with store.connect() as db:
        version = store.active(db)
        if not version:
            raise HTTPException(503, "Les fiches sont en cours de chargement. Réessayez dans quelques minutes.")
        try:
            state = agent.build(db, version["id"]).invoke({"question": body.question})
        except httpx.HTTPError as e:
            raise HTTPException(503, "Le modèle ne répond pas. Réessayez dans un instant.") from e
        seconds = time.monotonic() - started
        # The question itself is not stored: people write personal things here
        row = db.execute("INSERT INTO questions (version_id, outcome, seconds) VALUES (%s, %s, %s) RETURNING id",
                         (version["id"], state["outcome"], seconds)).fetchone()
    ANSWERS.labels(state["outcome"]).inc()
    SECONDS.observe(seconds)
    return {"id": row["id"], "answer": state["answer"], "outcome": state["outcome"], "sources": agent.sources(state),
            "seconds": round(seconds, 1)}


@app.post("/questions/{question_id}/opinion", status_code=204)
def opinion(question_id: int, body: Opinion):
    with store.connect() as db:
        done = db.execute("UPDATE questions SET helpful = %s WHERE id = %s", (body.helpful, question_id)).rowcount
    if not done:
        raise HTTPException(404, "Question inconnue")
    FEEDBACK.labels(str(body.helpful).lower()).inc()


@app.get("/metrics")
def metrics():
    with store.connect() as db:
        version = store.active(db)
    for name, value in ((version or {}).get("metrics") or {}).items():
        QUALITY.labels(name).set(value)
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
