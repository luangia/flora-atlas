"""Gate 2: rules PostgreSQL enforces whoever is writing. Fictional plants, always rolled back."""

import os
from pathlib import Path
from typing import get_args

import psycopg
import pytest
from psycopg import errors, sql

from flora_pipeline.curate.load import CurationError, load_reference, load_species, read_curated
from flora_pipeline.curate.models import Coverage, Species, Topic
from flora_pipeline.db import MIGRATIONS_DIR, migrate
from flora_pipeline.ingest.reference import LAYERS, promote

FIXTURES = Path(__file__).parent / "fixtures"
COUNTED = (
    "taxon", "taxon_name", "assertion", "citation", "claim", "interaction", "distribution",
    "historical_event", "conservation_assessment", "coverage",
)  # fmt: skip


@pytest.fixture
def plants(ref_db):
    """The three fictional plants, loaded. Maps slug to taxon id."""
    curated = read_curated(FIXTURES)
    for reference in curated.bibliography:
        load_reference(ref_db, reference)
    ids = {}
    for plant in curated.plants:  # normally the WCVP import creates these rows
        ids[plant.slug] = ref_db.execute(
            "INSERT INTO taxon (slug, accepted_name, rank, family, genus, wcvp_id, source_id) "
            "SELECT %s, %s, 'species', 'Exemplaceae', 'Exempla', %s, id FROM source "
            "WHERE key = 'example-flora' RETURNING id",
            (plant.slug, plant.slug.replace("-", " ").capitalize(), plant.wcvp_id),
        ).fetchone()[0]
        load_species(ref_db, plant.slug, curated.species.get(plant.slug, Species()))
    return ids


def commit_checks(conn):
    """Run the checks that normally wait for COMMIT."""
    conn.execute("SET CONSTRAINTS ALL IMMEDIATE")


def status(conn, taxon_id, topic):
    return conn.execute(
        "SELECT status, strongest_evidence FROM knowledge_state WHERE taxon_id = %s AND topic = %s",
        (taxon_id, topic),
    ).fetchone()


def add_assertion(conn, taxon_id, *, evidence="documented", method=None, origin="curated"):
    assertion_id = conn.execute(
        "INSERT INTO assertion (taxon_id, kind, topic, evidence_class, method, origin) "
        "VALUES (%s, 'claim', 'habitat', %s, %s, %s) RETURNING id",
        (taxon_id, evidence, method, origin),
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO claim (assertion_id, statement) VALUES (%s, 'Fictional.')", (assertion_id,)
    )
    return assertion_id


def cite(conn, assertion_id, stance="supports"):
    conn.execute(
        "INSERT INTO citation (assertion_id, source_id, stance) "
        "SELECT %s, id, %s FROM source WHERE key = 'example-flora'",
        (assertion_id, stance),
    )


# --- Evidence rules -----------------------------------------------------------------------


def test_citation_may_arrive_after_the_assertion(ref_db, plants):
    cite(ref_db, add_assertion(ref_db, plants["exempla-pauca"]))
    commit_checks(ref_db)


def test_assertion_without_citation_is_rejected(ref_db, plants):
    add_assertion(ref_db, plants["exempla-pauca"])
    with pytest.raises(errors.IntegrityConstraintViolation, match="no supporting citation"):
        commit_checks(ref_db)


def test_contradicting_citation_alone_is_not_enough(ref_db, plants):
    cite(ref_db, add_assertion(ref_db, plants["exempla-pauca"]), stance="contradicts")
    with pytest.raises(errors.IntegrityConstraintViolation, match="no supporting citation"):
        commit_checks(ref_db)


def test_last_citation_cannot_be_deleted(ref_db, plants):
    ref_db.execute("DELETE FROM citation")
    with pytest.raises(errors.IntegrityConstraintViolation, match="no supporting citation"):
        commit_checks(ref_db)


def test_details_cannot_be_deleted(ref_db, plants):
    ref_db.execute("DELETE FROM historical_event")
    with pytest.raises(errors.IntegrityConstraintViolation, match="no row in historical_event"):
        commit_checks(ref_db)


def test_details_must_match_the_kind(ref_db, plants):
    assertion_id = add_assertion(ref_db, plants["exempla-pauca"])
    with pytest.raises(errors.ForeignKeyViolation):
        ref_db.execute(
            "INSERT INTO interaction (assertion_id, interaction_type, partner_name) "
            "VALUES (%s, 'eaten_by', 'Nobody')",
            (assertion_id,),
        )


def test_whole_assertions_can_be_deleted(ref_db, plants):
    ref_db.execute("DELETE FROM assertion")
    commit_checks(ref_db)
    assert ref_db.execute("SELECT count(*) FROM citation").fetchone()[0] == 0


def test_evidence_class_is_required(ref_db, plants):
    with pytest.raises(errors.NotNullViolation):
        add_assertion(ref_db, plants["exempla-pauca"], evidence=None)


def test_undocumented_is_not_an_evidence_class(ref_db, plants):
    with pytest.raises(errors.CheckViolation):
        add_assertion(ref_db, plants["exempla-pauca"], evidence="undocumented")


def test_inferred_requires_a_method(ref_db, plants):
    with pytest.raises(errors.CheckViolation, match="inferred_states_method"):
        add_assertion(ref_db, plants["exempla-pauca"], evidence="inferred")


def test_nothing_found_requires_places_searched(ref_db, plants):
    with pytest.raises(errors.CheckViolation):
        ref_db.execute(
            "INSERT INTO coverage (taxon_id, topic, outcome, reviewed_on, sources_searched) "
            "VALUES (%s, 'habitat', 'nothing_found', '2026-01-01', '{}')",
            (plants["exempla-ignota"],),
        )


def test_datasets_still_need_full_provenance(ref_db):
    with pytest.raises(errors.CheckViolation, match="dataset_is_fully_described"):
        ref_db.execute("INSERT INTO source (key, title, citation) VALUES ('x', 'x', 'x')")


# --- What we know, and what we don't ------------------------------------------------------


def test_the_five_states_of_knowledge(ref_db, plants):
    rich, thin, unknown = (plants[f"exempla-{n}"] for n in ("abundans", "pauca", "ignota"))
    assert status(ref_db, rich, "characteristics") == ("known", "documented")
    assert status(ref_db, rich, "climate_elevation") == ("known", "inferred")
    assert status(ref_db, rich, "human_movement") == ("known", "uncertain")
    assert status(ref_db, rich, "pollination") == ("in_review", None)
    assert status(ref_db, thin, "pollination") == ("undocumented", None)
    assert status(ref_db, unknown, "pollination") == ("not_researched", None)


def test_unresearched_plant_has_a_full_row_of_honest_blanks(ref_db, plants):
    rows = ref_db.execute(
        "SELECT status, count(*) FROM knowledge_state WHERE taxon_id = %s GROUP BY status",
        (plants["exempla-ignota"],),
    ).fetchall()
    assert rows == [("not_researched", len(get_args(Topic)))]


def test_native_and_extinct_together(ref_db, plants):
    row = ref_db.execute(
        "SELECT level3_cod, establishment_means, extinct FROM distribution "
        "JOIN assertion ON id = assertion_id WHERE taxon_id = %s",
        (plants["exempla-abundans"],),
    ).fetchone()
    assert row == ("BAL", "native", True)


def test_event_keeps_its_uncertain_date_and_place(ref_db, plants):
    row = ref_db.execute(
        "SELECT date_edtf, year_earliest, year_latest, date_approximate, "
        "ST_X(place_geom), ST_Y(place_geom) FROM historical_event "
        "JOIN assertion ON id = assertion_id WHERE taxon_id = %s",
        (plants["exempla-abundans"],),
    ).fetchone()
    assert row == ("1690~/1700~", 1690, 1700, True, 4.26, 39.89)


def test_unverified_leads_are_never_published(ref_db, plants):
    published = ref_db.execute(
        "SELECT kind FROM published_assertion WHERE taxon_id = %s", (plants["exempla-abundans"],)
    ).fetchall()
    assert len(published) == 5
    assert ("interaction",) not in published


# --- Loading ------------------------------------------------------------------------------


def test_reloading_changes_nothing_and_spares_imported_rows(ref_db, plants):
    cite(ref_db, add_assertion(ref_db, plants["exempla-abundans"], origin="ingested"))

    def counts():
        return {
            t: ref_db.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(t))
            ).fetchone()[0]
            for t in COUNTED
        }

    before = counts()
    load_species(ref_db, "exempla-abundans", read_curated(FIXTURES).species["exempla-abundans"])
    assert counts() == before


def test_coverage_that_contradicts_imported_rows_is_refused(ref_db, plants):
    cite(ref_db, add_assertion(ref_db, plants["exempla-ignota"], origin="ingested"))
    species = Species(
        coverage=[
            Coverage(
                topic="habitat",
                outcome="nothing_found",
                reviewed_on="2026-01-01",
                sources_searched=["somewhere"],
            )
        ]
    )
    with pytest.raises(CurationError, match="contradicts the database: habitat"):
        load_species(ref_db, "exempla-ignota", species)


def test_removing_a_research_file_clears_what_it_said(ref_db, plants):
    load_species(ref_db, "exempla-abundans", Species())
    assert status(ref_db, plants["exempla-abundans"], "characteristics") == ("not_researched", None)


def test_unimported_plant_is_explained(ref_db):
    with pytest.raises(CurationError, match="exempla-nova: not in the database yet"):
        load_species(ref_db, "exempla-nova", Species())


def test_python_and_database_agree_on_topics(ref_db):
    rows = ref_db.execute("SELECT key FROM topic ORDER BY sort_order").fetchall()
    assert tuple(k for (k,) in rows) == get_args(Topic)


# --- Schema changes -----------------------------------------------------------------------


def test_reference_reload_updates_units_in_place(ref_db, plants):
    """Distributions point at WGSRPD units, so a reload must not delete and recreate them."""
    layer = next(x for x in LAYERS if x.table == "wgsrpd_l3")
    ref_db.execute(
        "CREATE TABLE staging.wgsrpd_l3 AS SELECT row_number() OVER ()::int AS sid, level3_cod, "
        "CASE level3_cod WHEN 'BAL' THEN 'Renamed' ELSE level3_nam END AS level3_nam, "
        "level2_cod, level1_cod, geom FROM ref.wgsrpd_l3"
    )
    source_id = ref_db.execute("SELECT source_id FROM ref.wgsrpd_l3 LIMIT 1").fetchone()[0]
    assert promote(ref_db, layer, source_id)[0] == 369
    name = ref_db.execute(
        "SELECT level3_nam FROM distribution JOIN ref.wgsrpd_l3 USING (level3_cod) "
        "WHERE level3_cod = 'BAL'"
    ).fetchone()[0]
    assert name == "Renamed"


@pytest.fixture
def empty_database(db):
    """A throwaway database, so migrations can be tested without touching yours."""
    url = os.environ["DATABASE_URL"]
    name = f"flora_test_{os.getpid()}"
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            with psycopg.connect(url, dbname=name, autocommit=True) as conn:
                conn.execute("CREATE EXTENSION postgis")
                yield conn
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def test_migrations_from_empty_and_from_stage_2(empty_database, tmp_path):
    conn = empty_database
    first = MIGRATIONS_DIR / "0001_source_and_ref.sql"
    (tmp_path / first.name).write_text(first.read_text())
    assert migrate(conn, tmp_path) == [first.name]
    conn.execute(
        "INSERT INTO source (key, title, publisher, url, version, license, citation, files, "
        "retrieved_at) VALUES ('old', 't', 'p', 'u', 'v', 'l', 'c', '[]', now())"
    )

    assert "0002_evidence_model.sql" in migrate(conn)
    assert conn.execute("SELECT key, kind FROM source").fetchall() == [("old", "dataset")]
    assert migrate(conn) == []
