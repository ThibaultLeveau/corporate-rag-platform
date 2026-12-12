"""Versioned passage origin, shared by isolated extractors, API and worker."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

FileType = Literal[
    "pdf",
    "docx",
    "xlsx",
    "pptx",
    "odt",
    "ods",
    "odp",
    "md",
    "txt",
    "csv",
    "tsv",
    "html",
    "htm",
    "eml",
    "xml",
    "dita",
    "ditamap",
    "json",
    "jsonl",
    "yaml",
    "yml",
    "toml",
    "ini",
    "log",
    "py",
    "js",
    "ts",
    "tsx",
    "jsx",
    "sql",
    "java",
    "sh",
    "css",
    "go",
    "rs",
    "c",
    "cpp",
    "h",
    "cs",
    "php",
    "rb",
    "rst",
    "adoc",
]
PACKAGES = {"docx", "xlsx", "pptx", "odt", "ods", "odp"}


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Cell(Source):
    kind: Literal["cell"] = "cell"
    sheet: str | None = Field(default=None, max_length=160)
    address: str = Field(pattern=r"^[A-Z]{1,3}[1-9][0-9]{0,6}$")
    heading: str | None = Field(default=None, max_length=96)
    label: str | None = Field(default=None, max_length=96)
    value: str = Field(min_length=1, max_length=550)


class Slide(Source):
    kind: Literal["slide"] = "slide"
    number: int = Field(ge=1, le=300)


class Lines(Source):
    kind: Literal["lines"] = "lines"
    start: int = Field(ge=1)
    end: int = Field(ge=1)


Location = Annotated[Cell | Slide | Lines, Field(discriminator="kind")]


class Chunk(Source):
    page: int | None = Field(default=None, ge=1, le=300)
    section: str | None = Field(default=None, max_length=160)
    location: Location | None = None
    body: str = Field(min_length=1, max_length=550)
