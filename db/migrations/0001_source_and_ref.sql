-- Stage 2: provenance + reference geography.
--   public.source  where every piece of data came from (reused by all later stages)
--   staging        data as delivered; disposable
--   ref            clean, typed, indexed layers the rest of the system trusts
-- Storage CRS is EPSG:4326 (ADR-007). Measure with ::geography or EPSG:6933.

CREATE SCHEMA staging;
CREATE SCHEMA ref;

CREATE TABLE source (
    id           integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    key          text NOT NULL UNIQUE,
    title        text NOT NULL,
    publisher    text NOT NULL,
    url          text NOT NULL,
    version      text NOT NULL,
    license      text NOT NULL,
    license_url  text,
    citation     text NOT NULL,
    notes        text,
    files        jsonb NOT NULL,          -- [{name, url, sha256}]
    retrieved_at timestamptz NOT NULL,
    loaded_at    timestamptz NOT NULL DEFAULT now()
);

-- Recording units for plant distributions. Bounded by political borders or coasts, so they
-- record a range but never define a plant's natural geography (ADR-002).
CREATE TABLE ref.wgsrpd_l3 (
    level3_cod text PRIMARY KEY,
    level3_nam text NOT NULL,
    level2_cod integer NOT NULL,
    level1_cod integer NOT NULL,
    source_id  integer NOT NULL REFERENCES source,
    geom       geometry(MultiPolygon, 4326) NOT NULL CHECK (ST_IsValid(geom))
);

-- The natural-geography layer. Biome and realm are NULL only for "Rock and Ice" (eco_id 0),
-- which the source gives biome number 11 (Tundra's number) but the name "N/A".
CREATE TABLE ref.resolve_ecoregion (
    eco_id     integer PRIMARY KEY,
    eco_name   text NOT NULL,
    biome_num  integer,
    biome_name text,
    realm      text,
    source_id  integer NOT NULL REFERENCES source,
    geom       geometry(MultiPolygon, 4326) NOT NULL CHECK (ST_IsValid(geom)),
    CHECK ((biome_num IS NULL) = (biome_name IS NULL))
);

-- Natural Earth basemap layers. Surrogate ids: the source's ne_id is not unique for rivers.
CREATE TABLE ref.ne_land (
    id         integer PRIMARY KEY,
    featurecla text,                      -- one genuine land row has no attributes at source
    min_zoom   double precision,
    source_id  integer NOT NULL REFERENCES source,
    geom       geometry(MultiPolygon, 4326) NOT NULL CHECK (ST_IsValid(geom))
);

CREATE TABLE ref.ne_lakes (
    id         integer PRIMARY KEY,
    featurecla text NOT NULL,             -- includes 'Reservoir' (human-made)
    name       text,
    min_zoom   double precision,
    source_id  integer NOT NULL REFERENCES source,
    geom       geometry(MultiPolygon, 4326) NOT NULL CHECK (ST_IsValid(geom))
);

CREATE TABLE ref.ne_rivers (
    id         integer PRIMARY KEY,
    featurecla text NOT NULL,
    name       text,
    min_zoom   double precision,
    source_id  integer NOT NULL REFERENCES source,
    geom       geometry(MultiLineString, 4326) NOT NULL
);

-- Political context only: optional and off by default (ADR-010).
CREATE TABLE ref.ne_admin0_lines (
    id         integer PRIMARY KEY,
    featurecla text NOT NULL,             -- distinguishes disputed/indefinite lines
    min_zoom   double precision,
    source_id  integer NOT NULL REFERENCES source,
    geom       geometry(MultiLineString, 4326) NOT NULL
);

CREATE INDEX wgsrpd_l3_geom_idx         ON ref.wgsrpd_l3         USING gist (geom);
CREATE INDEX resolve_ecoregion_geom_idx ON ref.resolve_ecoregion USING gist (geom);
CREATE INDEX ne_land_geom_idx           ON ref.ne_land           USING gist (geom);
CREATE INDEX ne_lakes_geom_idx          ON ref.ne_lakes          USING gist (geom);
CREATE INDEX ne_rivers_geom_idx         ON ref.ne_rivers         USING gist (geom);
CREATE INDEX ne_admin0_lines_geom_idx   ON ref.ne_admin0_lines   USING gist (geom);

-- One row per geometry we altered. Areas are planar square degrees: useless as areas, but
-- fine for the before/after ratio of a single feature.
CREATE TABLE ref.geometry_repair (
    layer           text NOT NULL,
    feature_key     text NOT NULL,
    reason          text NOT NULL,
    area_before     double precision NOT NULL,
    area_after      double precision NOT NULL,
    area_change_pct double precision GENERATED ALWAYS AS
        (100 * abs(area_after - area_before) / NULLIF(area_before, 0)) STORED,
    repaired_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (layer, feature_key)
);
