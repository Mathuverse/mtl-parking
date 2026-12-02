-- Staging tables: one per source file (see loader/sources.py), column names in snake_case,
-- values typed but otherwise as published. src_row is the 1-based data row in the file, so any
-- staged row can be traced back to its line. Geometry columns are derived, never loaded.
-- EPSG:32188 is NAD83 / MTM zone 8, the city's projected system (metres), used for snapping.

-- Signalisation (stationnement sur rue): one row per sign per pole version and action.
CREATE TABLE staging.sign (
  src_row             integer PRIMARY KEY,
  poteau_id_pot       integer NOT NULL,
  position_pop        integer,
  panneau_id_pan      integer NOT NULL,
  panneau_id_rpa      integer,
  description_rpa     text,
  code_rpa            text,
  fleche_pan          smallint,
  toponyme_pan        text,
  description_cat     text,
  poteau_version_pot  integer,
  date_conception_pot date,
  description_rac     text,
  date_execution_act  date,
  pas_sur_rue         boolean,
  description_rep     text NOT NULL,
  description_rtp     text,
  x_mtm8              double precision,
  y_mtm8              double precision,
  longitude           double precision NOT NULL,
  latitude            double precision NOT NULL,
  nom_arrond          text,
  geom      geometry(Point, 4326)  GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)) STORED,
  geom_mtm8 geometry(Point, 32188) GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(x_mtm8, y_mtm8), 32188)) STORED
);
CREATE INDEX ON staging.sign (poteau_id_pot);
CREATE INDEX ON staging.sign (panneau_id_rpa);
CREATE INDEX ON staging.sign (description_rep);
CREATE INDEX ON staging.sign USING gist (geom_mtm8);

-- Signalisation-codification RPA des panneaux (last updated by the city in 2020).
CREATE TABLE staging.rpa_code (
  src_row         integer PRIMARY KEY,
  panneau_id_rpa  integer NOT NULL UNIQUE,
  description_rpa text,
  code_rpa        text NOT NULL
);

-- Poteaux de signalisation (traffic and parking poles).
CREATE TABLE staging.pole (
  src_row             integer PRIMARY KEY,
  poteau_id_pot       integer NOT NULL UNIQUE,
  description_rtp     text,
  poteau_version_pot  integer,
  date_conception_pot date,
  pas_sur_rue         boolean,
  longitude           double precision NOT NULL,
  latitude            double precision NOT NULL,
  geom      geometry(Point, 4326)  GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)) STORED,
  geom_mtm8 geometry(Point, 32188) GENERATED ALWAYS AS (ST_Transform(ST_SetSRID(ST_MakePoint(longitude, latitude), 4326), 32188)) STORED
);
CREATE INDEX ON staging.pole USING gist (geom_mtm8);

-- Géobase - réseau routier: street centre lines, digitised in increasing address order.
CREATE TABLE staging.street_segment (
  src_row   integer PRIMARY KEY,
  id_trc    integer NOT NULL UNIQUE,
  deb_gch   integer,
  fin_gch   integer,
  arr_gch   text,
  sens_cir  smallint,
  classe    smallint,
  lie_voie  text,
  typ_voie  text,
  dir_voie  text,
  nom_voie  text,
  deb_drt   integer,
  fin_drt   integer,
  arr_drt   text,
  lim_gch   text,
  lim_drt   text,
  position  smallint,
  odonyme   text,
  geom      geometry(LineString, 4326) NOT NULL,
  geom_mtm8 geometry(LineString, 32188) GENERATED ALWAYS AS (ST_Transform(geom, 32188)) STORED
);
CREATE INDEX ON staging.street_segment USING gist (geom_mtm8);

-- Stationnements municipaux tarifés (Agence de mobilité durable). Rates are in cents.
CREATE TABLE staging.paid_place (
  src_row             integer PRIMARY KEY,
  no_place            text NOT NULL UNIQUE,
  longitude           double precision NOT NULL,
  latitude            double precision NOT NULL,
  centre_longitude    double precision,
  centre_latitude     double precision,
  statut              text,
  genre               text,
  type                text,
  autre_tete          text,
  nom_rue             text,
  sup_velo            integer,
  type_exploitation   text,
  tarif_horaire_cents integer,
  localisation        text,
  tarif_max_cents     integer,
  geom geometry(Point, 4326) GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)) STORED
);
CREATE INDEX ON staging.paid_place USING gist (geom);

CREATE TABLE staging.paid_regulation (
  src_row        integer PRIMARY KEY,
  code           text NOT NULL UNIQUE,
  type           text,
  date_debut_ddmm text,  -- season start, "DDMM"
  date_fin_ddmm  text,   -- season end, "DDMM"
  max_heures     double precision
);

CREATE TABLE staging.paid_place_regulation (
  src_row  integer PRIMARY KEY,
  no_place text NOT NULL,
  code     text NOT NULL
);
CREATE INDEX ON staging.paid_place_regulation (no_place);

CREATE TABLE staging.paid_regulation_period (
  src_row     integer PRIMARY KEY,
  code        text NOT NULL,
  period_id   integer NOT NULL,
  description text
);

CREATE TABLE staging.paid_period (
  src_row     integer PRIMARY KEY,
  period_id   integer NOT NULL UNIQUE,
  heure_debut time,
  heure_fin   time,
  lun boolean, mar boolean, mer boolean, jeu boolean, ven boolean, sam boolean, dim boolean
);

-- Payment machines. Both files contain test/inventory entries at 0,0: geom is NULL for those.
CREATE TABLE staging.paid_meter_on_street (
  src_row           integer PRIMARY KEY,
  no_borne          text NOT NULL,
  statut            text,
  nom_rue           text,
  zone_groupe_code  text,
  longitude         double precision NOT NULL,
  latitude          double precision NOT NULL,
  type_exploitation text,
  geom geometry(Point, 4326) GENERATED ALWAYS AS (
    CASE WHEN longitude = 0 AND latitude = 0 THEN NULL
         ELSE ST_SetSRID(ST_MakePoint(longitude, latitude), 4326) END) STORED
);

CREATE TABLE staging.paid_meter_off_street (
  src_row             integer PRIMARY KEY,
  no_borne            text NOT NULL,
  terrain             text,
  nom_rue_principale  text,
  statut              text,
  longitude           double precision NOT NULL,
  latitude            double precision NOT NULL,
  lun boolean, mar boolean, mer boolean, jeu boolean, ven boolean, sam boolean, dim boolean,
  heure_debut         time,
  heure_fin           time,
  tarif_horaire_cents integer,
  tarif_max_cents     integer,
  geom geometry(Point, 4326) GENERATED ALWAYS AS (
    CASE WHEN longitude = 0 AND latitude = 0 THEN NULL
         ELSE ST_SetSRID(ST_MakePoint(longitude, latitude), 4326) END) STORED
);

CREATE TABLE staging.paid_export_date (
  src_row     integer PRIMARY KEY,
  export_date date NOT NULL
);
