"""The two AI models, both running locally in Ollama. Nothing leaves the machine."""
import httpx

from assistant import config

client = httpx.Client(base_url=config.OLLAMA_URL, timeout=600)


def _post(path: str, body: dict) -> dict:
    response = client.post(path, json=body)
    response.raise_for_status()
    return response.json()


def ensure() -> None:
    """Download the models if they are missing (about 5 GB the first time)."""
    present = {m["name"] for m in client.get("/api/tags").json()["models"]}
    for model in (config.EMBED_MODEL, config.CHAT_MODEL):
        if model not in present and f"{model}:latest" not in present:
            print(f"downloading {model}...", flush=True)
            client.post("/api/pull", json={"model": model, "stream": False}, timeout=3600).raise_for_status()


def _embed(texts: list[str]) -> list[list[float]]:
    return _post("/api/embed", {"model": config.EMBED_MODEL, "input": texts})["embeddings"]


def embed_passages(passages: list[tuple[str, str]]) -> list[list[float]]:
    # These prefixes are how this model was trained to tell passages from questions
    return _embed([f"title: {title} | text: {text}" for title, text in passages])


def embed_question(question: str) -> list[float]:
    return _embed([f"task: search result | query: {question}"])[0]


def chat(messages: list[dict]) -> str:
    return _post("/api/chat", {
        "model": config.CHAT_MODEL, "messages": messages, "stream": False, "think": False,
        # As repeatable as possible, so that two exams can be compared. Another processor can still
        # change an answer: one more reason why the exam accepts a small drop.
        "options": {"temperature": 0, "seed": 1, "num_ctx": 4096, "num_predict": 300},
    })["message"]["content"].strip()
