from datetime import datetime
from typing import Annotated, Literal, TypeGuard, get_args
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    field_serializer,
    field_validator,
)

from service.blocks import (
    BlockType,
    Chunk,
    FileType,
    LayerWarning,
    Location,
    ReadingMethod,
)

Language = Literal["fr", "en"]
Role = Literal["owner", "admin", "member"]
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=96,
        pattern=r"^[^\x00-\x1f\x7f]+$",
    ),
]
Password = Annotated[SecretStr, Field(min_length=12, max_length=256)]
Token = Annotated[str, Field(pattern=r"^[\w-]{43}$")]


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Done(BaseModel):
    ok: bool = True


class Error(BaseModel):
    code: str


class Login(Payload):
    email: EmailStr
    password: Annotated[SecretStr, Field(min_length=1, max_length=256)]


class ChangePassword(Payload):
    current: SecretStr = Field(max_length=256)
    password: Password


class InvitationToken(Payload):
    token: Token


class Accept(InvitationToken):
    name: Name
    password: Password


class Organization(Payload):
    name: Name
    email: EmailStr


class PlatformOrg(BaseModel):
    id: UUID
    name: str
    email: str
    pending: bool


class Invite(Payload):
    email: EmailStr
    role: Literal["admin", "member"]


class Invitation(BaseModel):
    id: UUID
    email: str
    role: Role
    expires: datetime


class Link(InvitationToken):
    org_id: UUID
    expires: datetime


class Membership(BaseModel):
    id: UUID
    name: str
    language: Language
    preference: Language | None
    role: Role
    ready: bool


class Profile(BaseModel):
    id: UUID
    email: str
    name: str
    operator: bool
    csrf: str
    selected: UUID | None
    organizations: list[Membership]


class Preference(Payload):
    language: Language | None


class Defaults(Payload):
    language: Language
    name: Name


class Node(Payload):
    name: Name
    parent_id: UUID | None


class NodeInfo(Node):
    id: UUID


class EditNode(Node):
    confirmation: str | None = Field(None, max_length=64)


class Grants(Payload):
    common: bool = False
    branches: list[UUID] = Field(default_factory=list, max_length=200)
    teams: list[UUID] = Field(default_factory=list, max_length=200)


class MemberState(Payload):
    role: Role
    active: bool
    teams: list[UUID] = Field(max_length=200)
    grants: Grants


class Member(MemberState):
    id: UUID
    name: str
    email: str


class Directory(BaseModel):
    branches: list[NodeInfo]
    teams: list[NodeInfo]
    members: list[Member]
    invitations: list[Invitation]


class Access(BaseModel):
    branches: list[NodeInfo]
    teams: list[NodeInfo]
    grants: Grants


class Change(BaseModel):
    email: str
    lost: list[str]
    gained: list[str]


class Preview(BaseModel):
    changes: list[Change]
    confirmation: str


Purpose = Literal["generation", "embedding"]


class ProviderName(Payload):
    provider: Name


class Connection(ProviderName):
    key: SecretStr = Field(min_length=1, max_length=1024)


class ModelSelection(Payload):
    provider: Name
    model: Name


class Generation(ModelSelection):
    key: SecretStr | None = Field(None, min_length=1, max_length=1024)


class AvailableModels(BaseModel):
    provider: str
    models: list[str]


class Settings(BaseModel):
    providers: dict[str, list[str]]
    provider: str | None
    model: str | None
    configured: bool
    connected: list[str]


class IndexChange(Payload):
    # Both null explicitly select the operator's platform model.
    provider: Name | None
    model: Name | None
    reindex: bool = False


class IndexJob(BaseModel):
    provider: str | None
    model: str
    state: Literal["pending", "indexing", "failed"]
    error: str | None


class OrganizationIndex(BaseModel):
    providers: dict[str, list[str]]
    connected: list[str]
    provider: str | None
    model: str | None
    default_model: str | None
    indexed: bool
    job: IndexJob | None


class EmbeddingChoice(Payload):
    model: Name


class EmbeddingOptions(BaseModel):
    models: list[str]
    model: str | None
    indexed: bool


class Scope(Payload):
    branch_id: UUID | None = None
    team_id: UUID | None = None

    def model_post_init(self, context: object) -> None:
        if self.branch_id and self.team_id:
            raise ValueError("Only one audience")


Tag = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=32,
        pattern=r"^[^,\x00-\x1f\x7f]+$",
    ),
]


class FolderName(Payload):
    name: Name

    @field_validator("name")
    @classmethod
    def safe_name(cls, value: str) -> str:
        if value in {".", ".."} or "/" in value or "\\" in value:
            raise ValueError("Invalid folder name")
        return value


class FolderInput(FolderName, Scope):
    parent_id: UUID | None = None


class Folder(Scope):
    name: Name
    parent_id: UUID | None
    root: bool
    has_children: bool
    id: UUID
    editable: bool
    archived: bool


class FolderPath(BaseModel):
    trail: list[Folder]
    audience_path: list[str]


class FolderPage(BaseModel):
    items: list[Folder]
    total: int


class TagPage(BaseModel):
    items: list[str]
    total: int


class ResourceBatch(Payload):
    folder_id: UUID | None = None
    document_ids: list[UUID] = Field(default_factory=list, max_length=50)

    def model_post_init(self, context: object) -> None:
        if bool(self.folder_id) == bool(self.document_ids) or len(
            set(self.document_ids)
        ) != len(self.document_ids):
            raise ValueError("Select one folder or distinct documents")


class Destination(Scope):
    folder_id: UUID | None = None


class MoveTarget(Destination):
    folder_id: UUID | None


class Move(Payload):
    intent: Literal["relocate", "transfer"] | None = Field(
        default=None,
        description="Relocate requires an unchanged audience. Transfer requires a new audience. Omit only for older clients.",
    )
    source: ResourceBatch
    destination: MoveTarget


class ConfirmMove(Move):
    confirmation: str = Field(pattern=r"^[a-f0-9]{64}$")


class MoveImpact(BaseModel):
    expires: datetime = Field(
        description="PostgreSQL deadline for first use of the one-time confirmation."
    )
    outgoing_links: int = Field(
        default_factory=int,
        ge=0,
        exclude_if=lambda n: not n,
        description="Count of outbound internal links on selected publications. No destination is resolved. Omitted when zero.",
    )
    removed_notes: int = Field(default_factory=int, exclude_if=lambda n: not n)
    attachments: int = Field(default_factory=int, exclude_if=lambda n: not n)
    originals: int = Field(default_factory=int, exclude_if=lambda n: not n)
    documents: int
    folders: int
    gained: int
    lost: int
    changes_audience: bool
    confirmation: str


class TagEdit(Payload):
    document_ids: list[UUID] = Field(min_length=1, max_length=50)
    add: list[Tag] = Field(default_factory=list, max_length=20)
    remove: list[Tag] = Field(default_factory=list, max_length=20)

    def model_post_init(self, context: object) -> None:
        if len(set(self.document_ids)) != len(self.document_ids):
            raise ValueError("Duplicate document")
        self.add = sorted({tag.lower() for tag in self.add})
        self.remove = sorted({tag.lower() for tag in self.remove})
        if not (self.add or self.remove) or set(self.add).intersection(self.remove):
            raise ValueError("Choose distinct tags to add or remove")


class ConfirmPurge(ResourceBatch):
    confirmation: str = Field(
        pattern=r"^[a-f0-9]{64}$",
        description="One-use proof from the archive preview, bound to this exact selection and author.",
    )


class PurgeImpact(BaseModel):
    documents: int = Field(ge=0, le=1000)
    folders: int = Field(
        ge=0, le=1000, description="Includes the selected archived folder."
    )
    confirmation: str = Field(pattern=r"^[a-f0-9]{64}$")
    expires: datetime


class ArchiveChange(ResourceBatch):
    archived: bool
    reindex: bool = False


class Title(Payload):
    title: Name


Stage = Literal["pending", "indexing", "review", "ready", "failed"]


class FilePayload(Payload):
    format: FileType
    sha256: str | None = Field(
        default=None,
        pattern=r"^[a-fA-F0-9]{64}$",
        description="SHA-256 of the original bytes, as 64 hexadecimal digits before base64 encoding.",
    )
    content: str = Field(
        min_length=4, max_length=11184812, json_schema_extra={"format": "byte"}
    )


class Upload(FilePayload):
    preview_only: bool = Field(
        default_factory=bool,
        strict=True,
        description="Keep original bytes private. A replacement always preserves existing restrictions.",
    )


class Publication(Upload, Destination, Title):
    pass


# Only allow causes for which resuming the same original can succeed after
# restoring a service, changing OCR settings, renewal or explicit re-review.
RECOVERABLE = frozenset(
    {
        "interrupted",
        "recognition_expired",
        "recognition_limit",
        "embedding_failed",
        "rate_limit",
        "embedding_missing",
        "unavailable",
        "reindex_required",
        "ocr_missing",
        "ocr_failed",
        "ocr_disabled",
        "no_text",
        "forbidden",
        "not_found",
        "review_rejected",
        "content_expired",
        "import_cancelled",
    }
)


def can_retry(state: str, error: str | None) -> bool:
    if state == "skipped":
        return error == "import_cancelled"
    return state == "failed" and error in RECOVERABLE


ExcludedPages = Annotated[
    list[Annotated[int, Field(ge=1, le=300, strict=True)]],
    Field(
        max_length=299,
        description="Omitted pages, slides or logical parts of a reflowable document. They remain in the original.",
    ),
]


LegacyFormat = Literal["pdf", "docx", "md", "txt"]
LegacyState = Literal["pending", "indexing", "ready", "failed"]


def legacy_format(fmt: str) -> TypeGuard[LegacyFormat]:
    return fmt in get_args(LegacyFormat)


class VersionDetails(BaseModel):
    format: FileType
    state: Stage


class Version(BaseModel):
    preview_only: bool = Field(
        default_factory=bool,
        exclude_if=lambda value: not value,
        description="Only published evidence is shared. Original file and image links are disabled.",
    )
    details: VersionDetails | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Use these source attributes when present. The outer fields describe the V1 download and status.",
    )
    has_note: bool = Field(
        default_factory=bool,
        exclude_if=lambda value: not value,
        description="Present only for a contributor requesting note indicators.",
    )
    excluded_pages: ExcludedPages = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    retryable: bool = False
    number: int
    created: datetime
    format: FileType
    size: int
    state: Stage
    error: str | None
    restored_from: int | None = None
    passage_count: int | None = None
    reused_count: int | None = None
    ocr_count: int | None = None
    corrected_count: int | None = None

    # Database rows always carry the real format and state. Project only
    # at serialization time, never when deciding how to process a version.
    def model_post_init(self, context: object) -> None:
        if self.state == "review" or not legacy_format(self.format):
            self.details = VersionDetails(format=self.format, state=self.state)

    @field_serializer("format")
    def download_format(self, value: FileType) -> LegacyFormat:
        return value if legacy_format(value) else "txt"

    @field_serializer("state")
    def released_state(self, value: Stage) -> LegacyState:
        return "pending" if value == "review" else value


class ReviewCopy(BaseModel):
    id: UUID
    document_id: UUID
    source: int
    version: int
    state: Stage


class RestoreVersion(Payload):
    expected_latest: int = Field(strict=True, ge=1, le=2147483647)


class AttachmentReference(BaseModel):
    id: UUID
    filename: str
    downloadable: bool
    position: int = Field(
        ge=1,
        le=1200,
        description="One-based passage position within this specific attachment.",
    )


class VersionPassage(BaseModel):
    attachment: AttachmentReference | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    position: int
    page: int | None
    section: str | None
    location: Location | None = None
    body: str


DifferenceKind = Literal["added", "removed", "changed", "unchanged"]


class VersionDifference(BaseModel):
    kind: DifferenceKind
    before: VersionPassage | None
    after: VersionPassage | None


class VersionComparison(BaseModel):
    logical_parts: bool = Field(
        default_factory=bool,
        exclude_if=lambda v: not v,
        description="Page numbers represent logical text or illustration parts in a reflowable document.",
    )
    against_logical_parts: bool = Field(
        default_factory=bool,
        exclude_if=lambda v: not v,
        description="Page numbers represent logical text or illustration parts in a reflowable document.",
    )
    excluded_pages: ExcludedPages = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    against_excluded_pages: ExcludedPages = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    version: int
    against: int
    added: int
    removed: int
    changed: int
    unchanged: int
    total: int
    items: list[VersionDifference]


# The V1 Document and Conversation schemas forbid unknown properties. Emit
# extended metadata only when it carries information, never omit a scope.
class ServiceNowSource(Payload):
    related_url: str | None = None
    number: str
    revision: str
    language: str
    url: str
    synced: datetime
    filename: str | None = None


class Document(Destination, Title):
    servicenow: ServiceNowSource | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    published_logical_parts: bool = Field(
        default_factory=bool,
        exclude_if=lambda v: not v,
        description="Page numbers represent logical text or illustration parts in a reflowable document.",
    )
    published_preview_only: bool = Field(
        default_factory=bool,
        exclude_if=lambda value: not value,
        description="Only published evidence is shared. Original file and image links are disabled.",
    )
    published_excluded_pages: ExcludedPages = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    folder_name: Name | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    folder_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    article: bool = Field(default_factory=bool, exclude_if=lambda value: not value)
    tags: list[str] = Field(default_factory=list, exclude_if=lambda value: not value)
    archived: bool = Field(default_factory=bool, exclude_if=lambda value: not value)
    id: UUID
    latest: Version
    published: int | None
    editable: bool


class PublishedEdition(BaseModel):
    number: int
    format: FileType
    created: datetime


class Library(BaseModel):
    items: list[Document]
    total: int
    published_editions: dict[UUID, PublishedEdition] = Field(
        default_factory=dict,
        exclude_if=lambda value: not value,
        description="Published metadata by document ID when the latest attempt differs.",
    )


class PassageOrigin(BaseModel):
    attachment: AttachmentReference | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    article_block_id: UUID | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Target in the same version of the active article, if available.",
    )
    block_id: UUID
    start: int
    end: int
    kind: BlockType
    method: ReadingMethod


class Passage(BaseModel):
    servicenow: ServiceNowSource | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    logical_parts: bool = Field(
        default_factory=bool,
        exclude_if=lambda v: not v,
        description="Page numbers represent logical text or illustration parts in a reflowable document.",
    )
    preview_only: bool = Field(
        default_factory=bool,
        exclude_if=lambda value: not value,
        description="Only published evidence is shared. Original file and image links are disabled.",
    )
    excluded_pages: ExcludedPages = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    origin: PassageOrigin | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    article: bool = False
    position: int | None = None
    id: UUID
    document_id: UUID
    title: str
    version: int
    page: int | None
    section: str | None
    location: Location | None = None
    body: str


Question = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=1500, pattern=r"^[^\x00]+$"
    ),
]


MAX_SELECTION = 50
SELECTION_DESCRIPTION = (
    "Unique published document IDs within the selected audience. "
    "Any inaccessible entry invalidates the entire selection."
)


class Selection(Destination):
    include_subfolders: bool = Field(
        default_factory=bool,
        description="Include the selected folder's descendants. Defaults to false when neither spelling is supplied.",
    )
    recursive: bool = Field(
        default_factory=bool,
        exclude=True,
        description="Alias of include_subfolders for requests. If both are supplied they must agree. True requires folder_id.",
    )

    def model_post_init(self, context: object) -> None:
        super().model_post_init(context)
        # Normalize once for the visibility filter, saved checks and history.
        # Distinguish an omitted field from an explicit false.
        if "recursive" in self.model_fields_set:
            if (
                "include_subfolders" in self.model_fields_set
                and self.include_subfolders != self.recursive
            ):
                raise ValueError("Conflicting folder scope")
            self.include_subfolders = self.recursive
        if self.include_subfolders and self.folder_id is None:
            raise ValueError("Select a folder first")

    document_ids: list[UUID] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_SELECTION,
        description=SELECTION_DESCRIPTION,
    )

    @field_validator("document_ids")
    @classmethod
    def canonical_ids(cls, value: list[UUID] | None) -> list[UUID] | None:
        if value is None:
            return None
        if len(set(value)) != len(value):
            raise ValueError("Duplicate document")
        return sorted(value)


class Search(Selection):
    question: Question


class CheckInput(Search):
    passage_id: UUID


CheckState = Literal["pending", "running", "hit", "miss", "changed", "failed"]


class CheckReference(BaseModel):
    """Location within the currently published version. No passage body or previous location."""

    page: int | None
    section: str | None
    location: Location | None
    origin: PassageOrigin | None


class SearchCheck(Search):
    id: UUID
    document_id: UUID
    title: str
    version: int
    passage_id: UUID | None
    position: int | None
    reference: CheckReference | None = Field(
        description="Published reference, null when the expected passage changed or moved. Use passage_id to open the current citation."
    )
    state: CheckState
    rank: int | None = Field(ge=1, le=5)
    checked: datetime | None


class CheckPage(BaseModel):
    items: list[SearchCheck]
    total: int


AnswerMode = Literal["fast", "deep_think", "auto"]


class Ask(Search):
    mode: AnswerMode = Field(
        default="fast",
        description="Auto routes direct questions to Fast. Deep Think returns HTTP 202 and a private tracking URL.",
    )
    conversation_id: UUID | None = None


class PartialSource(BaseModel):
    logical_parts: bool = Field(
        default_factory=bool,
        exclude_if=lambda v: not v,
        description="Page numbers represent logical text or illustration parts in a reflowable document.",
    )
    document_id: UUID
    version: int
    title: str
    excluded_pages: ExcludedPages


class PublicSource(BaseModel):
    title: str
    url: str
    checked: str
    modified: str | None
    edition: str


class ResearchSource(BaseModel):
    passage_id: UUID | None = None
    document_id: UUID | None = None
    title: str
    version: int | None = None
    page: int | None = None
    section: str | None = None
    position: int | None = None
    public: PublicSource | None = None


class Attempt(BaseModel):
    query: str
    state: Literal["searching", "reading", "done", "error", "stopped"]
    sources: list[ResearchSource] = Field(default_factory=list)
    error: str | None = None


StrictIndex = Annotated[int, Field(strict=True, ge=1)]


class Mission(Payload):
    question: Question
    priority: Literal["essential", "secondary"]
    depends_on: list[StrictIndex] = Field(max_length=5)
    sources: Question
    expected: Question
    query: Question


class ResearchAction(BaseModel):
    mission: Mission
    public_topic: str | None = None
    attempts: list[Attempt] = Field(default_factory=list)
    covered: bool = False


class CheckedClaim(BaseModel):
    action: int
    source: ResearchSource
    text: str
    quote: str


class Disagreement(BaseModel):
    left: int
    right: int


class ResearchJournal(BaseModel):
    id: UUID
    phase: Literal[
        "queued",
        "planning",
        "searching",
        "checking",
        "retrying",
        "completed",
        "partial",
        "clarification",
        "cancelled",
        "failed",
    ] = "queued"
    active: int = 0
    actions: list[ResearchAction] = Field(default_factory=list)
    assumption: str | None = None
    clarification: str | None = None
    issues: list[str] = Field(default_factory=list)
    findings: list[CheckedClaim] = Field(default_factory=list)
    conflicts: list[Disagreement] = Field(default_factory=list)
    calls: int = 0
    reserved_tokens: int = 0
    passes: int = 0
    retries: int = 0


class Turn(BaseModel):
    mode: Literal["fast", "deep_think"] = "fast"
    requested_mode: AnswerMode = "fast"
    research: ResearchJournal | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    public_sources: list[PublicSource] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )
    partial_sources: list[PartialSource] = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    id: UUID
    question: str
    answer: str
    abstained: bool
    citations: list[UUID]


class Conversation(Selection):
    folder_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    include_subfolders: bool = Field(
        default_factory=bool, exclude_if=lambda value: not value
    )
    document_ids: list[UUID] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_SELECTION,
        description=SELECTION_DESCRIPTION,
        exclude_if=lambda value: value is None,
    )
    id: UUID
    preview: str
    updated: datetime


class Transcript(Conversation):
    turns: list[Turn]


class ResearchRequest(Ask):
    """Normalized request without the input-only recursive alias."""


class ResearchRun(BaseModel):
    mode: Literal["deep_think"] = "deep_think"
    request: ResearchRequest
    journal: ResearchJournal
    result: Transcript | None = None


class ReviewPassage(BaseModel):
    position: int
    chunk: Chunk


class ReviewFocus(BaseModel):
    page: int
    position: int
    reason: LayerWarning


CorrectionReason = Literal["number", "reference", "wording", "spacing"]


class ValueAlert(BaseModel):
    page: int
    position: int
    confidence: int


class ReadingRecovery(BaseModel):
    revision: int
    physical_pages: int
    pages: list[int] = Field(
        description="Unread pages, slides or logical parts eligible for a new comparison."
    )


class ReviewPage(BaseModel):
    image_pages: list[int] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Office slides or logical parts with picture pixels eligible for a new OCR pass. An empty list means no picture can be reread.",
    )
    recovery: ReadingRecovery | None = None
    value_alerts: list[ValueAlert] = Field(
        default_factory=list, exclude_if=lambda items: not items
    )
    recognition_id: UUID | None = None
    physical_pages: int | None = Field(
        default=None,
        description="Number of physical pages, slides, or logical parts for a reflowable document.",
    )
    excluded_pages: ExcludedPages = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    has_corrections: bool
    priorities: list[ReviewFocus]
    revision: int
    total: int
    items: list[ReviewPassage]


class ReviewAction(Payload):
    excluded_pages: ExcludedPages | None = Field(
        default=None,
        description="For approval only. Repeat the exact ordered list returned by the review.",
    )
    reason: CorrectionReason | None = None
    revision: int = Field(strict=True, ge=1, le=2147483647)
    action: Literal["correct", "approve", "reject"]
    position: int | None = Field(default=None, ge=1, le=1200, strict=True)
    body: str | None = Field(
        default=None,
        min_length=1,
        max_length=550,
        pattern=r"^[^\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+$",
    )

    def model_post_init(self, context: object) -> None:
        if self.action != "approve" and self.excluded_pages is not None:
            raise ValueError("Confirm exclusions only on approval")
        if self.action == "correct":
            if self.position is None or not self.body or not self.body.strip():
                raise ValueError("Choose a passage and enter text")
        elif (
            self.position is not None
            or self.body is not None
            or self.reason is not None
        ):
            raise ValueError("Save the correction before deciding")
