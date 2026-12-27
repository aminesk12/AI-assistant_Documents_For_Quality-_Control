import io
import os
import re
import unicodedata
import zipfile
from pathlib import Path

import psycopg
import pytest

from assistant import config, models, store

FIXTURES = Path(__file__).parent / "fixtures"
GUIDE = """<?xml version="1.0" encoding="UTF-8"?>
<Publication xmlns:dc="http://purl.org/dc/elements/1.1/" ID="{id}" spUrl="https://example.org/{id}">
<dc:title>{title}</dc:title><dc:date>modified 2026-01-02</dc:date><SousThemePere ID="N289">Bail</SousThemePere>
<Texte><Paragraphe>{text}</Paragraphe></Texte></Publication>"""


def archive(extra: dict[str, str] | None = None) -> bytes:
    """Two real guides, plus small invented ones."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for path in FIXTURES.glob("F*.xml"):
            z.writestr(path.name, path.read_bytes())
        for name, content in (extra or {}).items():
            z.writestr(f"{name}.xml", content)
    return buffer.getvalue()


def fake_embedding(text: str) -> list[float]:
    """Counts words: enough for similar texts to be close, without an AI model."""
    vector = [0.0] * 256
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    for word in re.findall(r"[a-z]{4,}", plain.split("| text:")[-1].split("query:")[-1]):
        vector[sum(ord(c) * 31**i for i, c in enumerate(word[:5])) % 256] += 1
    return vector if any(vector) else [1e-6] * 256


@pytest.fixture
def embedded(monkeypatch):
    """Record what is sent to the embedding model."""
    sent = []

    def embed(texts):
        sent.extend(texts)
        return [fake_embedding(t) for t in texts]
    monkeypatch.setattr(models, "_embed", embed)
    monkeypatch.setattr(models, "ensure", lambda: None)
    return sent


@pytest.fixture
def db(monkeypatch):
    base = os.getenv("TEST_DATABASE_URL", config.DATABASE_URL)
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute("DROP DATABASE IF EXISTS assistant_test WITH (FORCE)")
        admin.execute("CREATE DATABASE assistant_test")
    monkeypatch.setattr(config, "DATABASE_URL", base.rsplit("/", 1)[0] + "/assistant_test")
    store.migrate()
    store.migrate()  # must be repeatable
    with store.connect() as connection:
        yield connection
