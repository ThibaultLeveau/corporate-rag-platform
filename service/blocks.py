"""Versioned passage origin, shared by isolated extractors, API and worker."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from service import formats

# Keep the block module's existing interface for format-aware callers.
FileType = formats.FileType
IMAGE_TYPES = formats.IMAGE_TYPES
PACKAGES = formats.PACKAGES
COMPOUND_TYPES = formats.COMPOUND_TYPES
LARGE_FORMATS = formats.LARGE_FORMATS
MAIL_FORMATS = frozenset({"eml", "msg", "mbox"})
WORD_IMAGES = frozenset({"docx", "odt", "rtf", "doc", "pages"})
OFFICE_IMAGES = frozenset({"pptx", "odp", "ppt", "key"}) | WORD_IMAGES
PAGED_FORMATS = LARGE_FORMATS | OFFICE_IMAGES
MAX_BINARY_SIZE = 64 * 1024**2
INLINE_SIZE = 8 * 1024**2
COMPOUND = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


WordRole = Literal[
    "heading", "paragraph", "list", "footnote", "endnote", "quote", "code", "event"
]


class MailAttachment(Source):
    number: int = Field(
        ge=1,
        le=24,
        description="Original attachment ordinal within the message, counting rejected files.",
    )
    name: str = Field(min_length=1, max_length=255)
    format: FileType


class MailFailure(Source):
    number: int = Field(ge=1, le=24)
    reason: Literal[
        "invalid_file",
        "no_text",
        "unsupported_format",
        "macros_refused",
        "encrypted",
        "parser_limit",
        "dependency_missing",
        "ocr_disabled",
        "ocr_missing",
        "ocr_failed",
        "unresolved_cells",
        "image_sequence",
        "attachment_hidden",
    ]


class MailOrigin(Source):
    message: int = Field(
        ge=1,
        le=1200,
        description="Message position in the original file, starting at one.",
    )
    part: Literal["header", "body", "attachment"]
    subject: str | None = Field(
        default=None, min_length=1, max_length=160, exclude_if=lambda x: x is None
    )
    author: str | None = Field(
        default=None,
        min_length=1,
        max_length=320,
        exclude_if=lambda x: x is None,
        description="Declared author. Does not verify sender identity.",
    )
    sent: str | None = Field(
        default=None,
        max_length=40,
        exclude_if=lambda x: x is None,
        description="Declared send time in ISO 8601 with the source offset when known.",
    )
    attachment: MailAttachment | None = Field(
        default=None, exclude_if=lambda x: x is None
    )
    skipped: list[MailFailure] = Field(
        default_factory=list, max_length=24, exclude_if=lambda x: not x
    )

    def model_post_init(self, context: object) -> None:
        if (self.attachment is not None) != (self.part == "attachment"):
            raise ValueError("Invalid mail origin")


class Located(Source):
    mail: MailOrigin | None = Field(
        default=None,
        exclude_if=lambda x: x is None,
        description="Containing message and optional attachment for this specific anchor.",
    )


class Lines(Located):
    kind: Literal["lines"] = "lines"
    start: int = Field(ge=1)
    end: int = Field(ge=1)


class DataAddress(Source):
    pointer: str = Field(
        max_length=512,
        pattern=r"^(?:/(?:[^~/]|~[01])*)*$",
        description="JSON Pointer to this value in one record. Empty at the root. Array indices start at zero.",
    )
    record: int | None = Field(
        default=None,
        ge=1,
        le=1200,
        exclude_if=lambda value: value is None,
        description="One-based JSON Lines record or document number in a multi-document YAML stream.",
    )

    def parents(self) -> list[str]:
        return [
            s.replace("~1", "/").replace("~0", "~")
            for s in self.pointer.split("/")[1:-1]
        ]


XmlPath = list[Annotated[str, Field(min_length=1, max_length=312)]]


class DitaAnchor(Source):
    map: bool = Field(description="True for a DITA navigation map, false for a topic.")
    topic: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        exclude_if=lambda x: x is None,
        description="Original topic ID within this file, when declared.",
    )
    id: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        exclude_if=lambda x: x is None,
        description="Nearest local element ID within this topic or map.",
    )
    step: int | None = Field(
        default=None,
        ge=1,
        le=20000,
        exclude_if=lambda x: x is None,
        description="One-based step position among step siblings.",
    )

    def model_post_init(self, context: object) -> None:
        if self.map and (self.topic or self.step):
            raise ValueError("Invalid map address")


class Section(Located):
    dita: DitaAnchor | None = Field(
        default=None,
        exclude_if=lambda x: x is None,
        description="DITA scope of this XML element without link destinations.",
    )
    element: XmlPath | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        exclude_if=lambda value: value is None,
        description="Absolute XML path as expanded names, each followed by its one-based ordinal among siblings of the same name.",
    )
    program: formats.ProgramType | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Static source file extension. A single path element names the declaration when available.",
    )
    data: DataAddress | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Logical address of a scalar in a structured data or configuration file.",
    )
    chapter: int | None = Field(
        default=None,
        ge=1,
        le=500,
        exclude_if=lambda value: value is None,
        description="One-based EPUB chapter among linear reading-order documents, excluding navigation.",
    )
    kind: Literal["section"] = "section"
    lines: Lines | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Inclusive physical line range of this block in the source file, starting at one.",
    )
    block: int = Field(
        ge=1,
        le=1200,
        description="One-based visible block in this version or attachment.",
    )
    role: WordRole
    heading: int = Field(
        ge=0,
        le=1200,
        description="Nearest heading block, or zero for structured values and text before the first heading.",
    )
    path: list[Annotated[str, Field(min_length=1, max_length=160)]] = Field(
        max_length=10
    )
    level: int | None = Field(
        default=None, ge=1, le=10, exclude_if=lambda value: value is None
    )

    def model_post_init(self, context: object) -> None:
        if (
            (self.chapter is not None and self.lines is None)
            or (self.lines is not None and self.lines.end < self.lines.start)
            or (
                self.role == "event"
                and (
                    self.lines is None or self.chapter is not None or self.heading != 0
                )
            )
            or (
                self.element is not None
                and (
                    self.lines is None
                    or self.data is not None
                    or self.program is not None
                    or self.chapter is not None
                    or sum(map(len, self.element)) > 1024
                )
            )
            or (self.dita is not None and self.element is None)
            or self.heading > self.block
            or (
                self.program is not None
                and (
                    self.role != "code"
                    or self.data is not None
                    or self.chapter is not None
                    or self.lines is None
                    or self.heading != 0
                    or len(self.path) > 1
                )
            )
            or (
                self.data is None
                and self.program is None
                and bool(self.heading) != bool(self.path)
            )
            or (
                self.data is not None
                and (
                    self.heading != 0
                    or self.chapter is not None
                    or self.lines is None
                    or self.role != "paragraph"
                    or self.path != self.data.parents()
                )
            )
            or (self.heading == self.block) != (self.role == "heading")
            or (self.level is not None) != (self.role in ("heading", "list"))
        ):
            raise ValueError("Invalid section anchor")


class Slide(Located):
    block: int | None = Field(
        default=None, ge=1, le=1200, exclude_if=lambda value: value is None
    )
    kind: Literal["slide"] = "slide"
    number: int = Field(ge=1, le=300)


OcrLanguage = Literal["fr", "en", "fr+en"]


class ScanAdjustment(Source):
    denoise: bool
    black: int = Field(ge=0, le=254)
    white: int = Field(ge=1, le=255)

    def model_post_init(self, context: object) -> None:
        if (
            self.black >= self.white
            or not self.denoise
            and (self.black, self.white) == (0, 255)
        ):
            raise ValueError("Invalid scan adjustment")


class FormField(Source):
    type: Literal["text", "choice", "checkbox", "radio"]
    label: str = Field(
        min_length=1,
        max_length=160,
        description="Printed caption on the same PDF page, never the internal field name or tooltip.",
    )
    value: str = Field(
        min_length=1,
        max_length=360,
        description="Displayed value confirmed against the saved normal appearance.",
    )
    checked: bool | None = Field(default=None, exclude_if=lambda value: value is None)

    def model_post_init(self, context: object) -> None:
        if self.type in ("checkbox", "radio"):
            if self.checked is None or self.value != ("☑" if self.checked else "☐"):
                raise ValueError("Invalid visible control state")
        elif self.checked is not None:
            raise ValueError("Unexpected control state")


class GridPosition(Source):
    table: int = Field(
        ge=1, le=32, description="One-based ruled grid on the physical page."
    )
    row: int = Field(ge=1, le=1200)
    column: int = Field(ge=1, le=1200)
    address: str = Field(pattern=r"^[A-Z]{1,3}[1-9][0-9]{0,3}$")

    def model_post_init(self, context: object) -> None:
        from service.segments import column_name

        if self.address != column_name(self.column) + str(self.row):
            raise ValueError("Invalid grid address")


class Region(Located):
    diagram: Literal[True] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="The authorized preview shows the entire diagram, with this region outlined.",
    )
    shape: str | None = Field(
        default=None,
        pattern=r"^[-A-Za-z0-9_.:]{1,128}$",
        exclude_if=lambda value: value is None,
        description="Original visible shape or group identifier on this diagram page, when present.",
    )
    grid: GridPosition | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Address of a single transcribed PDF value. The worker binds approved row and column labels before indexing.",
    )
    field: FormField | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Verified visible PDF widget and its printed label.",
    )
    page_label: str | None = Field(
        default=None,
        min_length=1,
        max_length=96,
        exclude_if=lambda value: value is None,
        description="Display-only PDF page label. Use the one-based physical page for navigation. Labels may repeat.",
    )
    column: int | None = Field(
        default=None,
        ge=1,
        le=8,
        exclude_if=lambda value: value is None,
        description="One-based column from the left within this PDF text band, when identified.",
    )
    illustration: int | None = Field(
        default=None,
        ge=1,
        le=100,
        exclude_if=lambda value: value is None,
        description="Visible illustration in reading order within this document or attachment. Page denotes the logical part, not printed pagination.",
    )
    slide: int | None = Field(
        default=None, ge=1, le=300, exclude_if=lambda value: value is None
    )
    block: int | None = Field(
        default=None, ge=1, le=1200, exclude_if=lambda value: value is None
    )
    adjustment: ScanAdjustment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    ocr_languages: OcrLanguage | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    kind: Literal["region"] = "region"
    left: float = Field(ge=0, lt=1)
    top: float = Field(ge=0, lt=1)
    right: float = Field(gt=0, le=1)
    bottom: float = Field(gt=0, le=1)
    confidence: int | None = Field(default=None, ge=0, le=100)
    rotation: float = Field(default=0, ge=-360, le=360)
    corrected: bool = False

    def model_post_init(self, context: object) -> None:
        if self.shape is not None and not self.diagram:
            raise ValueError("A shape requires a diagram")
        if self.diagram and (
            self.confidence is not None
            or self.corrected
            or self.grid is not None
            or self.field is not None
            or self.slide is not None
            or self.illustration is not None
            or self.column is not None
        ):
            raise ValueError("Ambiguous diagram shape")
        if self.grid is not None and (
            self.confidence is None
            or self.rotation
            or self.column is not None
            or self.slide is not None
            or self.illustration is not None
        ):
            raise ValueError("Ambiguous scanned grid")
        if self.field is not None and (
            self.confidence is not None
            or self.slide is not None
            or self.illustration is not None
            or self.corrected
        ):
            raise ValueError("Ambiguous PDF control")
        if (self.page_label is not None or self.column is not None) and (
            self.slide is not None or self.illustration is not None
        ):
            raise ValueError("Ambiguous PDF location")
        if (self.slide is None) != (self.block is None):
            raise ValueError("Incomplete slide location")
        if self.illustration is not None and self.slide is not None:
            raise ValueError("Ambiguous illustration")
        if self.left >= self.right or self.top >= self.bottom:
            raise ValueError("Invalid bounds")


class Cell(Located):
    chapter: int | None = Field(
        default=None,
        ge=1,
        le=500,
        exclude_if=lambda value: value is None,
        description="One-based EPUB chapter among linear reading-order documents, excluding navigation.",
    )
    lines: Lines | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Inclusive source lines of the row in a text table, starting at one.",
    )
    region: Region | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="PDF cell value on the physical page. Table numbers restart on each page.",
    )
    slide: int | None = Field(
        default=None, ge=1, le=300, exclude_if=lambda value: value is None
    )
    block: int | None = Field(
        default=None, ge=1, le=1200, exclude_if=lambda value: value is None
    )
    kind: Literal["cell"] = "cell"

    def model_post_init(self, context: object) -> None:
        if self.chapter is not None and not self.lines:
            raise ValueError("Missing chapter lines")
        if self.lines and (
            self.lines.end < self.lines.start
            or self.sheet is not None
            or not self.table
            or self.slide is not None
            or self.region is not None
        ):
            raise ValueError("Ambiguous text table")
        if self.region is not None and (
            self.slide is not None
            or self.sheet is not None
            or not self.table
            or self.region.field is not None
            or self.region.diagram
            or self.region.slide is not None
            or self.region.illustration is not None
            or (self.region.confidence is not None and self.region.grid is None)
            or (
                self.region.grid is not None
                and (
                    self.region.grid.address != self.address
                    or str(self.region.grid.table) != self.table
                )
            )
        ):
            raise ValueError("Ambiguous PDF table")
        if (self.slide is None) != (self.block is None):
            raise ValueError("A slide table requires both a slide and a block number")

    sheet: str | None = Field(default=None, max_length=160)
    table: str | None = Field(
        default=None,
        min_length=1,
        max_length=96,
        exclude_if=lambda value: value is None,
    )
    address: str = Field(pattern=r"^[A-Z]{1,3}[1-9][0-9]{0,6}$")
    heading: str | None = Field(default=None, max_length=96)
    label: str | None = Field(default=None, max_length=96)
    value: str = Field(min_length=1, max_length=550)


class CaptureSettings(Source):
    enabled: bool = True
    languages: OcrLanguage = "fr+en"
    automatic_language: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
        description="Start with the bilingual engine and evaluate a single language on unambiguous regions.",
    )
    validation: Literal["uncertain", "scans", "all"] = "uncertain"
    threshold: int = Field(default=80, ge=1, le=100)
    page_limit: int = Field(default=30, ge=1, le=100)

    def model_post_init(self, context: object) -> None:
        if self.automatic_language and self.languages != "fr+en":
            raise ValueError("Automatic recognition needs both language packs")


class PageSettings(CaptureSettings):
    # A full-page reread is scoped to an explicit selection, never an org default.
    force: bool = False


Location = Annotated[
    Cell | Slide | Lines | Region | Section, Field(discriminator="kind")
]


class Fragment(Source):
    # Carry the parent text only once. Following fragments share the same
    # parent and use Unicode code point offsets in its normalized form.
    text: str | None = Field(default=None, max_length=160000)
    start: int = Field(ge=0, le=160000)


BlockType = Literal["paragraph", "section", "cell", "slide", "lines", "region"]
ReadingMethod = Literal["native", "ocr", "corrected", "article"]


ValueKind = Literal["amount", "date", "reference", "number"]


class UncertainValue(Source):
    kind: ValueKind
    start: int = Field(
        ge=0, lt=550, description="Unicode code points in the passage, inclusive."
    )
    end: int = Field(
        gt=0, le=550, description="Unicode code points in the passage, exclusive."
    )
    confidence: int = Field(
        ge=0, le=100, description="Rounded Tesseract score for the individual word."
    )


CellIssueKind = Literal["missing", "error"]


class CellIssue(Source):
    slide: int | None = Field(
        default=None, ge=1, le=300, exclude_if=lambda value: value is None
    )
    block: int | None = Field(
        default=None, ge=1, le=1200, exclude_if=lambda value: value is None
    )
    sheet: str = Field(min_length=1, max_length=160)
    table: str | None = Field(
        default=None,
        min_length=1,
        max_length=96,
        exclude_if=lambda value: value is None,
    )
    address: str = Field(pattern=r"^[A-Z]{1,3}[1-9][0-9]{0,6}$")
    reason: CellIssueKind
    attachment_id: UUID | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @field_validator("attachment_id", mode="before")
    @classmethod
    def from_jsonb(cls, value: object) -> object:
        # The database driver has already decoded JSONB into Python types.
        return UUID(value) if isinstance(value, str) else value


ISSUE_SAMPLES = 20


class CellIssues(Source):
    missing: int = Field(ge=0)
    errors: int = Field(ge=0)
    samples: list[CellIssue] = Field(min_length=1, max_length=ISSUE_SAMPLES)


class Chunk(Source):
    cell_issues: CellIssues | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    article_index: int | None = Field(
        default=None, ge=0, lt=2400, exclude_if=lambda value: value is None
    )
    uncertain_values: list[UncertainValue] = Field(
        default_factory=list, max_length=275, exclude_if=lambda items: not items
    )
    fragment: Fragment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    page: int | None = Field(default=None, ge=1, le=300)
    section: str | None = Field(default=None, max_length=160)
    location: Location | None = None
    body: str = Field(min_length=1, max_length=550)

    @property
    def region(self) -> Region | None:
        if isinstance(self.location, Cell):
            return self.location.region
        return self.location if isinstance(self.location, Region) else None

    def model_post_init(self, context: object) -> None:
        if (
            isinstance(self.location, Region)
            and self.location.slide is not None
            and self.location.slide != self.page
        ):
            raise ValueError("Invalid slide number")
        if (
            isinstance(self.location, Cell)
            and self.location.region is not None
            and self.page is None
        ):
            raise ValueError("A PDF cell requires a physical page")
        if isinstance(self.location, Region) and self.location.grid and not self.page:
            raise ValueError("A scanned cell requires a physical page")
        if (
            isinstance(self.location, Region)
            and self.location.diagram
            and self.page is None
        ):
            raise ValueError("A shape requires a page")
        if isinstance(self.location, Region) and self.location.field is not None:
            control = self.location.field
            if self.page is None or self.body != control.label + "\n" + control.value:
                raise ValueError("Inconsistent PDF field")
        if not self.uncertain_values:
            return
        if (
            not self.page
            or not isinstance(self.location, Region)
            or self.location.corrected
            or self.location.confidence is None
        ):
            raise ValueError("Invalid OCR value origin")
        previous = 0
        for word in self.uncertain_values:
            if not previous <= word.start < word.end <= len(self.body):
                raise ValueError("Invalid OCR word offset")
            previous = word.end


class AttachmentChunk(Chunk):
    """Only the worker may associate a validated preview with its origin."""

    attachment_id: UUID
    attachment_position: int = Field(ge=1, le=1200)


PageStatus = Literal[
    "native", "mixed", "ocr", "blank", "disabled", "unreadable", "failed"
]


LayerWarning = Literal["hidden", "incoherent"]


class ExtractedPage(Source):
    layer_warning: LayerWarning | None = None
    number: int = Field(ge=1, le=300)
    total: int = Field(ge=1, le=300)
    status: PageStatus
    scanned: bool = False
    chunks: list[Chunk] = Field(max_length=1200)
    error: Literal["ocr_missing", "ocr_failed"] | None = None

    def model_post_init(self, context: object) -> None:
        if self.number > self.total or any(c.page != self.number for c in self.chunks):
            raise ValueError("invalid_file")
        if (self.status == "failed") != bool(self.error):
            raise ValueError("invalid_file")
        if not self.chunks and self.status in ("native", "mixed", "ocr"):
            raise ValueError("no_text")
        if self.chunks and self.status == "blank":
            raise ValueError("invalid_file")
