"""The shape of curated YAML files. This is the first gate; PostgreSQL is the second.

Unknown fields are errors, so a typo is reported instead of silently ignored.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from flora_pipeline.curate.dates import year_bounds

# Mirrors the `topic` table; a test keeps the two in step.
Topic = Literal[
    "characteristics",
    "illustration",
    "native_range",
    "habitat",
    "climate_elevation",
    "adaptation",
    "pollination",
    "seed_dispersal",
    "associated_organisms",
    "evolution",
    "scientific_discovery",
    "domestication",
    "cultivation",
    "human_movement",
    "present_distribution",
    "conservation",
]


def _check_edtf(value: str) -> str:
    year_bounds(value)
    return value


Text = Annotated[str, Field(min_length=1)]
EdtfDate = Annotated[str, AfterValidator(_check_edtf)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# --- Bibliography ---------------------------------------------------------------------------


class Reference(Model):
    """A publication or web page. Datasets live in pipeline/sources.yaml instead."""

    key: Annotated[str, Field(pattern=r"^[a-z0-9]+([-_][a-z0-9]+)*$")]
    kind: Literal["publication", "webpage", "image_repository"]
    title: Text
    citation: Text
    publisher: Text | None = None
    url: Text | None = None
    doi: Text | None = None
    retrieved_on: date | None = None
    notes: Text | None = None

    @model_validator(mode="after")
    def _webpages_change(self) -> Self:
        if self.kind == "webpage" and not (self.url and self.retrieved_on):
            raise ValueError("a webpage needs `url` and `retrieved_on`, because pages change")
        return self


# --- Species --------------------------------------------------------------------------------


class Taxon(Model):
    slug: Annotated[str, Field(pattern=r"^[a-z]+(-[a-z]+)+$")]
    accepted_name: Text
    authorship: Text | None = None
    rank: Text = "species"
    family: Text
    genus: Text
    wcvp_id: Text | None = None
    ipni_id: Text | None = None
    gbif_taxon_key: int | None = None
    wikidata_qid: Annotated[str, Field(pattern=r"^Q\d+$")] | None = None
    source: Text


class Name(Model):
    name: Text
    kind: Literal["synonym", "common"]
    language: Text | None = None
    source: Text

    @model_validator(mode="after")
    def _language_for_common_names(self) -> Self:
        if (self.kind == "common") != (self.language is not None):
            raise ValueError("`language` is required for common names and only for them")
        return self


class Citation(Model):
    source: Text
    locator: Text | None = None
    stance: Literal["supports", "contradicts"] = "supports"


class Assertion(Model):
    """What every statement about a plant must carry."""

    evidence: Literal["documented", "inferred", "uncertain"]
    method: Text | None = None
    verified_on: date | None = None  # leave out until someone has read the source
    citations: Annotated[list[Citation], Field(min_length=1)]

    @model_validator(mode="after")
    def _evidence_rules(self) -> Self:
        if self.evidence == "inferred" and not self.method:
            raise ValueError("inferred evidence needs a `method` saying how it was inferred")
        if not any(c.stance == "supports" for c in self.citations):
            raise ValueError("at least one citation must support the statement")
        return self


class Claim(Assertion):
    topic: Topic
    statement: Text
    value: dict[str, Any] | None = None


class Interaction(Assertion):
    topic: Topic
    interaction_type: Literal[
        "pollinated_by", "visited_by", "dispersed_by", "eaten_by", "symbiosis_with"
    ]
    partner_name: Text
    note: Text | None = None


class Distribution(Assertion):
    level3_cod: Text
    establishment_means: Literal["native", "introduced", "uncertain"]
    degree_of_establishment: Literal["cultivated", "casual", "established", "invasive"] | None = (
        None
    )
    extinct: bool = False
    location_doubtful: bool = False

    @property
    def topic(self) -> Topic:
        return "native_range" if self.establishment_means == "native" else "present_distribution"


class Place(Model):
    name: Text
    lon: Annotated[float, Field(ge=-180, le=180)] | None = None
    lat: Annotated[float, Field(ge=-90, le=90)] | None = None
    precision_km: Annotated[float, Field(gt=0)] | None = None

    @model_validator(mode="after")
    def _point_is_complete(self) -> Self:
        if len({v is None for v in (self.lon, self.lat, self.precision_km)}) != 1:
            raise ValueError("give `lon`, `lat` and `precision_km` together, or none of them")
        return self


class HistoricalEvent(Assertion):
    topic: Topic
    event_type: Literal[
        "description",
        "collection",
        "domestication",
        "cultivation",
        "trade",
        "introduction",
        "naturalization",
        "extinction_in_wild",
        "reintroduction",
    ]
    narrative: Text
    date: EdtfDate | None = None
    place: Place | None = None


class ConservationAssessment(Assertion):
    assessor: Text
    category: Text
    scope: Literal["global", "regional", "national"]
    assessed_year: int
    criteria: Text | None = None

    @property
    def topic(self) -> Topic:
        return "conservation"


class Illustration(Model):
    kind: Literal["plate", "herbarium_specimen", "photo"]
    image_url: Text
    creator: Text | None = None
    work_title: Text | None = None
    year: int | None = None
    license: Text
    taxon_checked_on: date | None = None
    source: Text


class Coverage(Model):
    """We searched for this topic. Record it especially when nothing was found."""

    topic: Topic
    outcome: Literal["nothing_found", "partial", "substantial"]
    reviewed_on: date
    sources_searched: Annotated[list[Text], Field(min_length=1)]
    note: Text | None = None


class Species(Model):
    taxon: Taxon
    names: list[Name] = []
    claims: list[Claim] = []
    interactions: list[Interaction] = []
    distributions: list[Distribution] = []
    events: list[HistoricalEvent] = []
    conservation: list[ConservationAssessment] = []
    illustrations: list[Illustration] = []
    coverage: list[Coverage] = []

    def assertions(self) -> list[Claim | Interaction | Distribution | HistoricalEvent]:
        return [
            *self.claims,
            *self.interactions,
            *self.distributions,
            *self.events,
            *self.conservation,
        ]

    def cited_sources(self) -> set[str]:
        return (
            {self.taxon.source}
            | {x.source for x in (*self.names, *self.illustrations)}
            | {c.source for a in self.assertions() for c in a.citations}
        )

    @model_validator(mode="after")
    def _coverage_agrees_with_content(self) -> Self:
        topics = [c.topic for c in self.coverage]
        repeated = {t for t in topics if topics.count(t) > 1}
        if repeated:
            raise ValueError(f"coverage lists a topic twice: {', '.join(sorted(repeated))}")
        present = {a.topic for a in self.assertions()}
        if self.illustrations:
            present.add("illustration")
        for c in self.coverage:
            if c.outcome == "nothing_found" and c.topic in present:
                raise ValueError(
                    f"coverage says nothing was found on {c.topic}, but content exists"
                )
            # Distribution topics are normally filled by the WCVP import, not by this file.
            imported = c.topic in {"native_range", "present_distribution"}
            if c.outcome != "nothing_found" and c.topic not in present and not imported:
                raise ValueError(f"coverage says {c.topic} is {c.outcome}, but there is no content")
        return self
