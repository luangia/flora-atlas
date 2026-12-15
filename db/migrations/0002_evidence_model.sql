-- Stage 3: the evidence-driven model.
--   Everything the atlas says about a plant is an `assertion`, with one set of evidence rules.
--   What we searched for, and did not find, is recorded in `coverage`.

-- ---------------------------------------------------------------- sources ----
-- `source` now also holds publications and web pages, which have no files or data licence.
ALTER TABLE source
    ADD COLUMN kind text NOT NULL DEFAULT 'dataset'
        CHECK (kind IN ('dataset', 'publication', 'webpage', 'image_repository')),
    ADD COLUMN doi text,
    ALTER COLUMN publisher    DROP NOT NULL,
    ALTER COLUMN url          DROP NOT NULL,
    ALTER COLUMN version      DROP NOT NULL,
    ALTER COLUMN license      DROP NOT NULL,
    ALTER COLUMN files        DROP NOT NULL,
    ALTER COLUMN retrieved_at DROP NOT NULL,
    ADD CONSTRAINT dataset_is_fully_described CHECK (
        kind <> 'dataset'
        OR num_nulls(publisher, url, version, license, files, retrieved_at) = 0),
    ADD CONSTRAINT webpage_has_url_and_date CHECK (
        kind <> 'webpage' OR num_nulls(url, retrieved_at) = 0);

-- --------------------------------------------------------------- identity ----
CREATE TABLE taxon (
    id             integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slug           text NOT NULL UNIQUE CHECK (slug ~ '^[a-z]+(-[a-z]+)+$'),
    accepted_name  text NOT NULL UNIQUE,
    authorship     text,
    rank           text NOT NULL DEFAULT 'species',
    family         text NOT NULL,
    genus          text NOT NULL,
    wcvp_id        text UNIQUE,
    ipni_id        text UNIQUE,
    gbif_taxon_key bigint UNIQUE,
    wikidata_qid   text UNIQUE,
    source_id      integer NOT NULL REFERENCES source
);

-- `origin` separates rows owned by curated YAML from rows imported from datasets, so that
-- reloading one never deletes the other.
CREATE TABLE taxon_name (
    id        integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    taxon_id  integer NOT NULL REFERENCES taxon ON DELETE CASCADE,
    name      text NOT NULL,
    kind      text NOT NULL CHECK (kind IN ('synonym', 'common')),
    language  text,                          -- BCP 47 code, e.g. 'en'
    origin    text NOT NULL CHECK (origin IN ('curated', 'ingested')),
    source_id integer NOT NULL REFERENCES source,
    CHECK ((kind = 'common') = (language IS NOT NULL)),
    UNIQUE NULLS NOT DISTINCT (taxon_id, kind, name, language)
);

CREATE TABLE illustration (
    id              integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    taxon_id        integer NOT NULL REFERENCES taxon ON DELETE CASCADE,
    kind            text NOT NULL CHECK (kind IN ('plate', 'herbarium_specimen', 'photo')),
    image_url       text NOT NULL,
    creator         text,
    work_title      text,
    year            integer,
    license         text NOT NULL,
    taxon_checked_on date,                   -- when we confirmed it shows this species
    source_id       integer NOT NULL REFERENCES source
);

-- ------------------------------------------------- what could be known ----
CREATE TABLE topic (
    key        text PRIMARY KEY,
    dimension  text NOT NULL
        CHECK (dimension IN ('identity', 'geography', 'ecology', 'history', 'present_day')),
    label      text NOT NULL,
    sort_order integer NOT NULL UNIQUE
);

INSERT INTO topic (key, dimension, label, sort_order) VALUES
    ('characteristics',      'identity',    'Form and characteristics',  10),
    ('illustration',         'identity',    'Botanical illustration',    20),
    ('native_range',         'geography',   'Native range',              30),
    ('habitat',              'geography',   'Habitat',                   40),
    ('climate_elevation',    'geography',   'Climate and elevation',     50),
    ('adaptation',           'ecology',     'Environmental adaptations', 60),
    ('pollination',          'ecology',     'Pollination',               70),
    ('seed_dispersal',       'ecology',     'Seed dispersal',            80),
    ('associated_organisms', 'ecology',     'Associated organisms',      90),
    ('evolution',            'history',     'Evolutionary context',     100),
    ('scientific_discovery', 'history',     'Scientific discovery',     110),
    ('domestication',        'history',     'Domestication',            120),
    ('cultivation',          'history',     'Cultivation and use',      130),
    ('human_movement',       'history',     'Trade and introduction',   140),
    ('present_distribution', 'present_day', 'Present-day distribution', 150),
    ('conservation',         'present_day', 'Conservation',             160);

-- ------------------------------------------------------------- assertions ----
CREATE TABLE assertion (
    id             integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    taxon_id       integer NOT NULL REFERENCES taxon ON DELETE CASCADE,
    kind           text NOT NULL CHECK (kind IN (
        'claim', 'interaction', 'distribution', 'historical_event', 'conservation_assessment')),
    topic          text NOT NULL REFERENCES topic,
    -- How well the world's evidence supports this. "Undocumented" is absent on purpose: it
    -- describes a topic with nothing to assert (see `coverage`), not an assertion.
    evidence_class text NOT NULL CHECK (evidence_class IN ('documented', 'inferred', 'uncertain')),
    method         text,                     -- how it was inferred
    verified_on    date,                     -- when we checked the source; NULL = unverified lead
    origin         text NOT NULL CHECK (origin IN ('curated', 'ingested')),
    UNIQUE (id, kind),                       -- target for the detail tables' foreign keys
    CONSTRAINT inferred_states_method CHECK (evidence_class <> 'inferred' OR method IS NOT NULL)
);
CREATE INDEX assertion_taxon_topic_idx ON assertion (taxon_id, topic);

CREATE TABLE citation (
    id           integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assertion_id integer NOT NULL REFERENCES assertion ON DELETE CASCADE,
    source_id    integer NOT NULL REFERENCES source,
    locator      text,                       -- page, figure or record number
    stance       text NOT NULL DEFAULT 'supports' CHECK (stance IN ('supports', 'contradicts')),
    UNIQUE NULLS NOT DISTINCT (assertion_id, source_id, locator, stance)
);

-- Detail tables. Each has a constant `kind`, so the foreign key (assertion_id, kind) makes it
-- impossible to attach, say, event details to an assertion declared as a claim.
CREATE TABLE claim (
    assertion_id integer PRIMARY KEY,
    kind         text NOT NULL DEFAULT 'claim' CHECK (kind = 'claim'),
    statement    text NOT NULL,
    value        jsonb,
    FOREIGN KEY (assertion_id, kind) REFERENCES assertion (id, kind) ON DELETE CASCADE
);

CREATE TABLE interaction (
    assertion_id     integer PRIMARY KEY,
    kind             text NOT NULL DEFAULT 'interaction' CHECK (kind = 'interaction'),
    -- visited_by is separate because a flower visitor is not necessarily a pollinator.
    interaction_type text NOT NULL CHECK (interaction_type IN (
        'pollinated_by', 'visited_by', 'dispersed_by', 'eaten_by', 'symbiosis_with')),
    partner_name     text NOT NULL,
    note             text,
    FOREIGN KEY (assertion_id, kind) REFERENCES assertion (id, kind) ON DELETE CASCADE
);

-- Four separate questions, because a plant can be native to a place AND extinct there.
CREATE TABLE distribution (
    assertion_id            integer PRIMARY KEY,
    kind                    text NOT NULL DEFAULT 'distribution' CHECK (kind = 'distribution'),
    level3_cod              text NOT NULL REFERENCES ref.wgsrpd_l3,
    establishment_means     text NOT NULL
        CHECK (establishment_means IN ('native', 'introduced', 'uncertain')),
    degree_of_establishment text
        CHECK (degree_of_establishment IN ('cultivated', 'casual', 'established', 'invasive')),
    extinct                 boolean NOT NULL DEFAULT false,
    location_doubtful       boolean NOT NULL DEFAULT false,
    FOREIGN KEY (assertion_id, kind) REFERENCES assertion (id, kind) ON DELETE CASCADE
);
CREATE INDEX distribution_level3_idx ON distribution (level3_cod);

CREATE TABLE historical_event (
    assertion_id       integer PRIMARY KEY,
    kind               text NOT NULL DEFAULT 'historical_event' CHECK (kind = 'historical_event'),
    event_type         text NOT NULL CHECK (event_type IN (
        'description', 'collection', 'domestication', 'cultivation', 'trade', 'introduction',
        'naturalization', 'extinction_in_wild', 'reintroduction')),
    narrative          text NOT NULL,
    date_edtf          text,                 -- as written: the truth
    year_earliest      integer,              -- derived, for sorting and drawing; NULL = open
    year_latest        integer,
    date_approximate   boolean NOT NULL DEFAULT false,
    place_name         text,
    place_geom         geometry(Point, 4326),
    place_precision_km double precision CHECK (place_precision_km > 0),
    CHECK (year_earliest <= year_latest),
    CHECK (date_edtf IS NOT NULL OR num_nonnulls(year_earliest, year_latest) = 0),
    CHECK (place_geom IS NULL OR num_nulls(place_name, place_precision_km) = 0),
    FOREIGN KEY (assertion_id, kind) REFERENCES assertion (id, kind) ON DELETE CASCADE
);

CREATE TABLE conservation_assessment (
    assertion_id  integer PRIMARY KEY,
    kind          text NOT NULL DEFAULT 'conservation_assessment'
        CHECK (kind = 'conservation_assessment'),
    assessor      text NOT NULL,
    category      text NOT NULL,
    scope         text NOT NULL CHECK (scope IN ('global', 'regional', 'national')),
    assessed_year integer NOT NULL,
    criteria      text,
    FOREIGN KEY (assertion_id, kind) REFERENCES assertion (id, kind) ON DELETE CASCADE
);

-- An assertion must have its details and at least one supporting citation. Those rows can only
-- be inserted after the assertion, so the check is DEFERRED: it runs at COMMIT.
CREATE FUNCTION check_assertion_complete() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    target     integer;
    target_kind text;
    has_detail boolean;
BEGIN
    IF TG_TABLE_NAME = 'assertion' THEN
        target := NEW.id;
    ELSE
        target := OLD.assertion_id;          -- a citation or detail row was removed or changed
    END IF;

    SELECT kind INTO target_kind FROM assertion WHERE id = target;
    IF NOT FOUND THEN
        RETURN NULL;                         -- the whole assertion was deleted: nothing to check
    END IF;

    IF NOT EXISTS (SELECT FROM citation WHERE assertion_id = target AND stance = 'supports') THEN
        RAISE EXCEPTION 'assertion % (%) has no supporting citation', target, target_kind
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    EXECUTE format('SELECT EXISTS (SELECT FROM %I WHERE assertion_id = $1)', target_kind)
        INTO has_detail USING target;        -- detail tables are named after their kind
    IF NOT has_detail THEN
        RAISE EXCEPTION 'assertion % has no row in %', target, target_kind
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END $$;

CREATE CONSTRAINT TRIGGER assertion_complete AFTER INSERT OR UPDATE ON assertion
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_assertion_complete();
CREATE CONSTRAINT TRIGGER citation_still_complete AFTER UPDATE OR DELETE ON citation
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_assertion_complete();
CREATE CONSTRAINT TRIGGER claim_still_complete AFTER UPDATE OR DELETE ON claim
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_assertion_complete();
CREATE CONSTRAINT TRIGGER interaction_still_complete AFTER UPDATE OR DELETE ON interaction
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_assertion_complete();
CREATE CONSTRAINT TRIGGER distribution_still_complete AFTER UPDATE OR DELETE ON distribution
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_assertion_complete();
CREATE CONSTRAINT TRIGGER event_still_complete AFTER UPDATE OR DELETE ON historical_event
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_assertion_complete();
CREATE CONSTRAINT TRIGGER conservation_still_complete
    AFTER UPDATE OR DELETE ON conservation_assessment
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_assertion_complete();

-- -------------------------------------------------------------- coverage ----
-- A record that we searched for a topic. No row means nobody has looked yet.
CREATE TABLE coverage (
    taxon_id         integer NOT NULL REFERENCES taxon ON DELETE CASCADE,
    topic            text NOT NULL REFERENCES topic,
    outcome          text NOT NULL CHECK (outcome IN ('nothing_found', 'partial', 'substantial')),
    reviewed_on      date NOT NULL,
    sources_searched text[] NOT NULL CHECK (cardinality(sources_searched) > 0),
    note             text,
    PRIMARY KEY (taxon_id, topic)
);

-- ----------------------------------------------------------------- views ----
-- The publishing gate: exports read assertions only through this view.
CREATE VIEW published_assertion AS
SELECT id, taxon_id, kind, topic, evidence_class, method, verified_on, origin
FROM assertion
WHERE verified_on IS NOT NULL;

-- Every plant × every topic. Combinations with no rows come out as 'not_researched', so
-- forgetting to record something can never read as "undocumented".
CREATE VIEW knowledge_state AS
WITH item AS (
    SELECT taxon_id, topic, evidence_class, verified_on IS NOT NULL AS verified FROM assertion
    UNION ALL
    SELECT taxon_id, 'illustration', 'documented', taxon_checked_on IS NOT NULL FROM illustration
), tally AS (
    SELECT taxon_id, topic,
           count(*)                         AS items,
           count(*) FILTER (WHERE verified) AS verified_items,
           CASE WHEN bool_or(evidence_class = 'documented') FILTER (WHERE verified) THEN 'documented'
                WHEN bool_or(evidence_class = 'inferred')   FILTER (WHERE verified) THEN 'inferred'
                WHEN bool_or(verified)                                              THEN 'uncertain'
           END AS strongest_evidence
    FROM item GROUP BY taxon_id, topic
)
SELECT x.id AS taxon_id, x.slug, t.dimension, t.key AS topic, t.sort_order,
       CASE
           -- The search record and the assertions disagree: curation must be fixed.
           WHEN c.outcome = 'nothing_found' AND n.items > 0      THEN 'inconsistent'
           WHEN c.outcome <> 'nothing_found' AND n.items IS NULL THEN 'inconsistent'
           WHEN n.verified_items > 0                             THEN 'known'
           WHEN n.items > 0                                      THEN 'in_review'
           WHEN c.outcome = 'nothing_found'                      THEN 'undocumented'
           ELSE 'not_researched'
       END AS status,
       n.strongest_evidence,
       COALESCE(n.verified_items, 0) AS verified_items,
       c.outcome AS coverage, c.reviewed_on, c.sources_searched
FROM taxon x
CROSS JOIN topic t
LEFT JOIN coverage c ON c.taxon_id = x.id AND c.topic = t.key
LEFT JOIN tally n    ON n.taxon_id = x.id AND n.topic = t.key;
