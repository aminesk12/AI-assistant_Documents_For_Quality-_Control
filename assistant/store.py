"""Everything that touches the database."""
import hashlib
import json
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from assistant import config, models
from assistant.guides import Chunk

BATCH = 16


def connect() -> psycopg.Connection:
    connection = psycopg.connect(config.DATABASE_URL, row_factory=dict_row, autocommit=True)
    if connection.execute("SELECT 1 FROM pg_type WHERE typname = 'vector'").fetchone():
        register_vector(connection)
    return connection


def migrate() -> None:
    with psycopg.connect(config.DATABASE_URL) as connection:
        connection.execute("SELECT pg_advisory_xact_lock(1)")  # the API and Airflow may start together
        connection.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))


def _hash(chunk: Chunk) -> str:
    return hashlib.sha256(f"{config.EMBED_MODEL}\0{chunk.title}\0{chunk.text}".encode()).hexdigest()


def add_version(db: psycopg.Connection, chunks: list[Chunk]) -> int:
    """Store a candidate. Only passages never seen before are sent to the model."""
    by_hash = {_hash(c): c for c in chunks}
    known = {r["hash"] for r in db.execute("SELECT hash FROM vectors WHERE hash = ANY(%s)", (list(by_hash),))}
    new = [h for h in by_hash if h not in known]
    print(f"{len(chunks)} passages, {len(new)} new", flush=True)
    for start in range(0, len(new), BATCH):
        batch = new[start:start + BATCH]
        vectors = models.embed_passages([(by_hash[h].title, by_hash[h].text) for h in batch])
        with db.cursor() as cursor:  # saved as it goes: an interrupted load resumes here
            cursor.executemany("INSERT INTO vectors VALUES (%s, %s::vector) ON CONFLICT DO NOTHING",
                               [(h, str(v)) for h, v in zip(batch, vectors, strict=True)])
        if start % (BATCH * 10) == 0:
            print(f"  {start + len(batch)}/{len(new)}", flush=True)
    with db.transaction():
        version = db.execute("INSERT INTO versions (models, guides) VALUES (%s, %s) RETURNING id",
                             (f"{config.EMBED_MODEL} + {config.CHAT_MODEL}", len({c.guide_id for c in chunks}))
                             ).fetchone()["id"]
        with db.cursor() as cursor, cursor.copy(
                "COPY chunks (version_id, guide_id, title, url, updated, text, hash) FROM STDIN") as copy:
            for h, c in by_hash.items():
                copy.write_row((version, c.guide_id, c.title, c.url, c.updated, c.text, h))
    return version


def active(db: psycopg.Connection) -> dict | None:
    return db.execute("SELECT * FROM versions WHERE status = 'active'").fetchone()


def close_version(db: psycopg.Connection, version: int, metrics: dict, problems: list[str]) -> None:
    """Publish a good candidate, or keep a bad one aside with the reasons."""
    with db.transaction():
        if not problems:
            db.execute("UPDATE versions SET status = 'retired' WHERE status = 'active'")
        db.execute("UPDATE versions SET status = %s, metrics = %s, problems = %s WHERE id = %s",
                   ("rejected" if problems else "active", json.dumps(metrics), problems, version))
        # Keep the last 5 versions
        db.execute("DELETE FROM versions WHERE status <> 'active' AND id <= %s - 5", (version,))


def rollback(db: psycopg.Connection) -> int | None:
    """Return to the version that was active before."""
    with db.transaction():
        previous = db.execute("SELECT max(id) AS id FROM versions WHERE status = 'retired'").fetchone()["id"]
        if previous:
            db.execute("UPDATE versions SET status = 'rejected', problems = ARRAY['rolled back by hand'] "
                       "WHERE status = 'active'")
            db.execute("UPDATE versions SET status = 'active' WHERE id = %s", (previous,))
    return previous


def search(db: psycopg.Connection, version: int, question: str, limit: int = 30) -> list[dict]:
    """Search by meaning and by words, then merge the two rankings.

    Meaning finds "caution" when the guide says "dépôt de garantie". Words find exact
    terms such as "Daaf". Similarity is computed on every passage: with a few thousand,
    it takes milliseconds and misses nothing, unlike an approximate index.
    """
    vector = str(models.embed_question(question))
    return db.execute("""
        WITH mine AS (
          SELECT c.*, 1 - (v.embedding <=> %(vector)s::vector) AS similarity
          FROM chunks c JOIN vectors v USING (hash) WHERE version_id = %(version)s
        ), q AS (
          SELECT to_tsquery('fr', coalesce(nullif(string_agg(quote_literal(word), ' | '), ''), 'aucun')) AS words
          FROM unnest(tsvector_to_array(to_tsvector('fr', %(question)s))) AS word
        ), by_meaning AS (
          SELECT id, row_number() OVER (ORDER BY similarity DESC) AS rank FROM mine ORDER BY similarity DESC LIMIT 30
        ), by_words AS (
          SELECT m.id, row_number() OVER (ORDER BY ts_rank_cd(m.words, q.words, 1) DESC) AS rank
          FROM mine m, q WHERE m.words @@ q.words ORDER BY ts_rank_cd(m.words, q.words, 1) DESC LIMIT 30
        )
        SELECT m.id, m.guide_id, m.title, m.url, m.updated, m.text, m.similarity
        FROM mine m LEFT JOIN by_meaning a USING (id) LEFT JOIN by_words b USING (id)
        WHERE a.id IS NOT NULL OR b.id IS NOT NULL
        ORDER BY coalesce(1.0 / (60 + a.rank), 0) + 0.5 * coalesce(1.0 / (60 + b.rank), 0) DESC, m.id
        LIMIT %(limit)s
    """, {"vector": vector, "version": version, "question": question, "limit": limit}).fetchall()
