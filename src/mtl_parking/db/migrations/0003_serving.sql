-- What the app serves, rebuilt from staging by `mtl-parking-loader build` in one transaction.
--   serving.sign:         every live sign, its parsed rule (sub-plates merged into the sign above)
--   serving.pole:         where each live pole sits on the street network
--   serving.curb_stretch: pieces of curb with the set of signs that apply to them

CREATE SCHEMA serving;

CREATE TABLE meta.build_run (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  started_at   timestamptz NOT NULL DEFAULT now(),
  finished_at  timestamptz,
  status       text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'built', 'failed')),
  load_run_id  bigint REFERENCES meta.load_run (id),
  loader_version text NOT NULL,
  stats        jsonb NOT NULL DEFAULT '{}',
  error        text
);

CREATE TABLE serving.sign (
  sign_id        integer PRIMARY KEY,          -- PANNEAU_ID_PAN
  pole_id        integer NOT NULL,
  position       integer NOT NULL,             -- top to bottom
  code           text,
  text           text NOT NULL,
  arrow          smallint NOT NULL,
  rule           jsonb,                        -- label format; NULL: not parsed
  unparsed_reason text,
  attached_to    integer,                      -- a sub-plate: the sign it modifies
  borough        text,
  geom           geometry(Point, 4326) NOT NULL
);
CREATE INDEX ON serving.sign (pole_id);

CREATE TABLE serving.pole (
  pole_id     integer PRIMARY KEY,
  segment_id  integer,                         -- NULL: no street within the snapping distance
  side        char(1) CHECK (side IN ('L', 'R')),
  pos_m       double precision,
  dist_m      double precision,
  candidates  smallint NOT NULL DEFAULT 0,     -- segments within 15 m
  geom        geometry(Point, 4326) NOT NULL
);

CREATE TABLE serving.curb_stretch (
  stretch_id  integer PRIMARY KEY,
  segment_id  integer NOT NULL,
  side        char(1) NOT NULL CHECK (side IN ('L', 'R')),
  start_m     double precision NOT NULL,
  end_m       double precision NOT NULL,
  sign_ids    integer[] NOT NULL,
  street      text,
  borough     text,
  geom        geometry(LineString, 4326)
);
CREATE INDEX ON serving.curb_stretch USING gist (geom);
CREATE INDEX ON serving.curb_stretch (segment_id);
