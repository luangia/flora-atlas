-- Stage 5: from recorded ranges to natural regions.
--
-- Two separate answers, never mixed:
--   candidate_ecoregion  calculated: which ecoregions lie inside the units a plant is recorded in
--   home_ecoregion       researched: which ecoregions a source says the plant grows in
-- A coarse unit overlaps many ecoregions the plant never reaches, so candidates are not habitat.

-- ---------------------------------------------------------------- areas ----
-- Square kilometres in an equal-area projection (EPSG:6933). An outline that passes the 180°
-- line even slightly would be flung across the world by the projection, so trim it first.
CREATE FUNCTION ref.area_km2(g geometry) RETURNS double precision
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
    SELECT ST_Area(ST_Transform(
        CASE WHEN ST_XMin(g) < -180 OR ST_XMax(g) > 180
             THEN ST_Intersection(g, ST_MakeEnvelope(-180, -90, 180, 90, 4326))
             ELSE g END, 6933)) / 1e6
$$;

ALTER TABLE ref.wgsrpd_l3
    ADD COLUMN area_km2 double precision GENERATED ALWAYS AS (ref.area_km2(geom)) STORED;
ALTER TABLE ref.resolve_ecoregion
    ADD COLUMN area_km2 double precision GENERATED ALWAYS AS (ref.area_km2(geom)) STORED;

-- -------------------------------------------------------------- overlay ----
-- Every unit × every ecoregion, cut once for the whole planet. Plants share units, so each
-- plant's overlaps are then a quick sum, however many plants there are.
CREATE TABLE ref.unit_ecoregion (
    level3_cod text NOT NULL REFERENCES ref.wgsrpd_l3 ON DELETE CASCADE,
    eco_id     integer NOT NULL REFERENCES ref.resolve_ecoregion ON DELETE CASCADE,
    area_km2   double precision NOT NULL CHECK (area_km2 > 0),
    PRIMARY KEY (level3_cod, eco_id)
);
CREATE INDEX unit_ecoregion_eco_idx ON ref.unit_ecoregion (eco_id);

-- What the overlay was made from, to know when it must be redone. At most one row.
CREATE TABLE ref.overlay_run (
    only_row    boolean PRIMARY KEY DEFAULT true CHECK (only_row),
    inputs      jsonb NOT NULL,
    computed_at timestamptz NOT NULL DEFAULT now()
);

-- ----------------------------------------------------- home ecoregions ----
ALTER TABLE assertion DROP CONSTRAINT assertion_kind_check;
ALTER TABLE assertion ADD CONSTRAINT assertion_kind_check CHECK (kind IN (
    'claim', 'interaction', 'distribution', 'historical_event', 'conservation_assessment',
    'home_ecoregion'));

CREATE TABLE home_ecoregion (
    assertion_id integer PRIMARY KEY,
    kind         text NOT NULL DEFAULT 'home_ecoregion' CHECK (kind = 'home_ecoregion'),
    eco_id       integer NOT NULL REFERENCES ref.resolve_ecoregion,
    note         text,
    FOREIGN KEY (assertion_id, kind) REFERENCES assertion (id, kind) ON DELETE CASCADE
);
CREATE CONSTRAINT TRIGGER home_ecoregion_still_complete AFTER UPDATE OR DELETE ON home_ecoregion
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_assertion_complete();

-- ----------------------------------------------------------------- views ----
-- Units where a plant is native. Extinct ones count (the range is natural history); units whose
-- location is doubtful don't.
CREATE VIEW native_unit AS
SELECT DISTINCT a.taxon_id, d.level3_cod
FROM published_assertion a
JOIN distribution d ON d.assertion_id = a.id
WHERE d.establishment_means = 'native' AND NOT d.location_doubtful;

-- The recorded range as one shape, without the borders between its units.
CREATE VIEW native_range AS
SELECT n.taxon_id,
       array_agg(n.level3_cod ORDER BY n.level3_cod) AS units,
       sum(w.area_km2)                               AS area_km2,
       ST_Multi(ST_Union(w.geom))                    AS geom
FROM native_unit n JOIN ref.wgsrpd_l3 w USING (level3_cod)
GROUP BY n.taxon_id;

-- Always inferred: the class and method are part of the view, so no row can claim otherwise.
CREATE VIEW candidate_ecoregion AS
WITH range AS (
    SELECT taxon_id, sum(area_km2) AS area_km2
    FROM native_unit JOIN ref.wgsrpd_l3 USING (level3_cod) GROUP BY taxon_id
), overlap AS (
    SELECT taxon_id, eco_id, sum(area_km2) AS overlap_km2
    FROM native_unit JOIN ref.unit_ecoregion USING (level3_cod) GROUP BY taxon_id, eco_id
)
SELECT o.taxon_id, o.eco_id, e.eco_name, e.biome_name, e.realm, o.overlap_km2,
       o.overlap_km2 / r.area_km2 AS share_of_range,
       o.overlap_km2 / e.area_km2 AS share_of_ecoregion,
       -- Outlines from different sources never line up exactly. Tiny by BOTH measures means
       -- noise; a small ecoregion lying wholly inside a huge range is real.
       o.overlap_km2 < 0.001 * r.area_km2 AND o.overlap_km2 < 0.01 * e.area_km2 AS is_sliver,
       'inferred'::text AS evidence_class,
       'Overlap of the WGSRPD units where WCVP records the plant as native with RESOLVE '
       'ecoregions, measured in EPSG:6933. It shows what lies inside the recorded units, not '
       'where in them the plant grows.'::text AS method
FROM overlap o
JOIN range r USING (taxon_id)
JOIN ref.resolve_ecoregion e USING (eco_id);

-- How precisely we can name each plant's natural regions.
CREATE VIEW range_precision AS
SELECT t.id AS taxon_id, t.slug,
       CASE WHEN h.homes > 0      THEN 'narrowed'    -- research names the ecoregions
            WHEN c.candidates = 1 THEN 'single'      -- only one is possible
            WHEN c.candidates > 1 THEN 'broad'       -- many are possible: don't rank them
            ELSE 'unknown' END    AS precision,
       COALESCE(h.homes, 0)       AS home_ecoregions,
       COALESCE(c.candidates, 0)  AS candidates,
       COALESCE(c.slivers, 0)     AS slivers,
       1 - c.covered              AS share_outside_ecoregions  -- lakes, and coastlines that differ
FROM taxon t
LEFT JOIN (SELECT taxon_id, count(*) FILTER (WHERE NOT is_sliver) AS candidates,
                  count(*) FILTER (WHERE is_sliver) AS slivers, sum(share_of_range) AS covered
           FROM candidate_ecoregion GROUP BY taxon_id) c ON c.taxon_id = t.id
LEFT JOIN (SELECT taxon_id, count(*) AS homes FROM published_assertion
           WHERE kind = 'home_ecoregion' GROUP BY taxon_id) h ON h.taxon_id = t.id;

-- Research and range disagree. Always empty in a healthy database.
CREATE VIEW home_outside_range AS
SELECT a.taxon_id, t.slug, e.eco_name
FROM assertion a
JOIN home_ecoregion h ON h.assertion_id = a.id
JOIN taxon t ON t.id = a.taxon_id
JOIN ref.resolve_ecoregion e USING (eco_id)
WHERE NOT EXISTS (SELECT FROM native_unit n JOIN ref.unit_ecoregion u USING (level3_cod)
                  WHERE n.taxon_id = a.taxon_id AND u.eco_id = h.eco_id);

-- Checked at COMMIT, because an import replaces a plant's units one row at a time.
CREATE FUNCTION check_home_in_range() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    plant   integer;
    problem record;
BEGIN
    IF TG_TABLE_NAME = 'assertion' THEN
        plant := OLD.taxon_id;
    ELSE
        SELECT taxon_id INTO plant FROM assertion WHERE id = NEW.assertion_id;
    END IF;
    SELECT * INTO problem FROM home_outside_range WHERE taxon_id = plant LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION '%: home ecoregion "%" is outside the recorded native range',
            problem.slug, problem.eco_name USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END $$;

CREATE CONSTRAINT TRIGGER home_in_range AFTER INSERT OR UPDATE ON home_ecoregion
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_home_in_range();
CREATE CONSTRAINT TRIGGER home_still_in_range_after_move AFTER UPDATE ON distribution
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_home_in_range();
CREATE CONSTRAINT TRIGGER home_still_in_range AFTER UPDATE OR DELETE ON assertion
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (OLD.kind = 'distribution')
    EXECUTE FUNCTION check_home_in_range();
