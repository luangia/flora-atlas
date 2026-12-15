"""The contract between the pipeline and the website.

Python writes these files and TypeScript reads them. `make export-schema` turns the models into
a JSON Schema and TypeScript types. Raise FORMAT when a change would break the website's code.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

FORMAT = 1

Evidence = Literal["documented", "inferred", "uncertain"]
# West, south, east, north. East may pass 180.
Bounds = Annotated[list[float], Field(min_length=4, max_length=4)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class Source(Model):
    key: str
    title: str
    citation: str
    url: str | None
    license: str | None
    license_url: str | None


class Citation(Model):
    source: str  # a Source key
    locator: str | None
    stance: Literal["supports", "contradicts"]


class Statement(Model):
    """Something a source supports. Nothing unverified is ever exported."""

    topic: str
    topic_label: str
    statement: str
    evidence: Evidence
    method: str | None
    citations: list[Citation]


class Region(Model):
    """An ecoregion that research says the plant grows in."""

    eco_id: int  # finds its shape in the map tiles
    name: str
    biome: str | None
    note: str | None
    evidence: Evidence
    method: str | None
    citations: list[Citation]


class RecordedUnit(Model):
    code: str
    name: str
    extinct: bool


class CommonName(Model):
    name: str
    language: str


class Plant(Model):
    format: Literal[1] = FORMAT
    slug: str
    name: str
    authorship: str | None
    family: str
    common_names: list[CommonName]
    synonyms: list[str]
    # narrowed: research names its regions. single or broad: only the recorded area is known.
    precision: Literal["narrowed", "single", "broad", "unknown"]
    regions: list[Region]
    recorded_units: list[RecordedUnit]
    recorded_area_km2: int
    bounds: Bounds  # what the map shows first
    statements: list[Statement]
    sources: list[Source]


class PlantSummary(Model):
    slug: str
    name: str
    common_name: str | None
    family: str


class Atlas(Model):
    """Everything shared by all plants."""

    format: Literal[1] = FORMAT
    plants: list[PlantSummary]
    map_sources: list[Source]  # every dataset drawn on the map


class Contract(Model):
    """Wrapper so that one schema holds every file's shape."""

    atlas: Atlas
    plant: Plant
