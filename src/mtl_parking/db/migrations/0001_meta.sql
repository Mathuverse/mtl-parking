-- Schemas and load bookkeeping.
--   meta:    load runs and the files each run read
--   staging: typed copies of the raw files, replaced as a whole by each successful load
-- PostGIS is created by the database owner's superuser (homelab: make db-add NAME=parking
-- EXT=postgis), not here: the app role is not a superuser.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'postgis') THEN
    RAISE EXCEPTION 'PostGIS is not installed in this database. Homelab: make db-add NAME=parking EXT=postgis. Local: docker compose up -d db.';
  END IF;
END $$;

CREATE SCHEMA meta;
CREATE SCHEMA staging;

CREATE TABLE meta.load_run (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  started_at   timestamptz NOT NULL DEFAULT now(),
  finished_at  timestamptz,
  status       text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'staged', 'failed')),
  loader_version text NOT NULL,
  error        text
);

CREATE TABLE meta.load_file (
  run_id       bigint NOT NULL REFERENCES meta.load_run (id) ON DELETE CASCADE,
  source_key   text NOT NULL,
  path         text NOT NULL,
  url          text,
  portal_last_modified text,      -- as the portal reports it
  downloaded_at timestamptz,
  bytes        bigint,
  sha256       text,
  encoding     text NOT NULL,
  row_count    integer NOT NULL,
  issues       jsonb NOT NULL DEFAULT '[]',
  PRIMARY KEY (run_id, source_key)
);
