CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS unaccent;

DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_ts_config WHERE cfgname = 'fr') THEN
    CREATE TEXT SEARCH CONFIGURATION fr (COPY = french);
    ALTER TEXT SEARCH CONFIGURATION fr ALTER MAPPING FOR hword, hword_part, word WITH unaccent, french_stem;
  END IF;
END $$;

-- Each load of the guides is a new version. Only one is active, and older ones allow a rollback.
CREATE TABLE IF NOT EXISTS versions (
  id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  status TEXT NOT NULL DEFAULT 'candidate' CHECK (status IN ('candidate', 'active', 'rejected', 'retired')),
  models TEXT NOT NULL,
  guides INT NOT NULL,
  metrics JSONB,
  problems TEXT[]
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_version ON versions (status) WHERE status = 'active';

-- Vectors are kept by content: an unchanged passage is never computed twice
CREATE TABLE IF NOT EXISTS vectors (
  hash TEXT PRIMARY KEY,
  embedding vector NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  version_id INT NOT NULL REFERENCES versions ON DELETE CASCADE,
  guide_id TEXT NOT NULL,
  title TEXT NOT NULL,
  url TEXT NOT NULL,
  updated TEXT NOT NULL,
  text TEXT NOT NULL,
  hash TEXT NOT NULL REFERENCES vectors,
  words tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('fr', title), 'A') || setweight(to_tsvector('fr', text), 'B')) STORED
);
CREATE INDEX IF NOT EXISTS chunks_version ON chunks (version_id);
CREATE INDEX IF NOT EXISTS chunks_words ON chunks USING gin (words);

CREATE TABLE IF NOT EXISTS questions (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  asked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  version_id INT REFERENCES versions ON DELETE SET NULL,
  outcome TEXT NOT NULL,
  seconds REAL NOT NULL,
  helpful BOOLEAN
);
