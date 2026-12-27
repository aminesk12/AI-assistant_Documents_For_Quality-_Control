"""Every setting, with a default that works in Docker Compose."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://assistant:assistant@localhost:5434/assistant")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
CHAT_MODEL = os.getenv("CHAT_MODEL", "gemma4:e2b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "embeddinggemma")

SOURCE_URL = os.getenv(
    "SOURCE_URL", "https://lecomarquage.service-public.gouv.fr/vdd/3.5/part/zip/vosdroits-latest.zip")
# Topics of service-public.gouv.fr to load. Empty = all of them (about 3,000 guides, hours without a GPU).
TOPICS = [t for t in os.getenv("TOPICS", "N289,N103,N323").split(",") if t]

CHUNK_CHARS = 900
MAX_CHUNKS_PER_GUIDE = 15
CHUNKS_IN_PROMPT = 4
# Below this similarity, nothing in the guides is about the question
MIN_SIMILARITY = float(os.getenv("MIN_SIMILARITY", "0.35"))
