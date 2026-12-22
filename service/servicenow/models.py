"""Typed settings, protocol and responses. No secret-bearing model is returned."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, SecretStr, StringConstraints, model_validator

from service.schemas import AnswerMode, Name, Payload, Question

SysId = Annotated[str, StringConstraints(pattern="^[0-9a-f]{32}$")]
Origin = Annotated[
    str, StringConstraints(pattern=r"^https://[a-z0-9][a-z0-9.-]{1,240}[a-z0-9]$")
]
Purpose = Literal["reader", "index", "queue", "dispatch"]
Publication = Literal[
    "knowledge",
    "incident",
    "problem",
    "sc_cat_item",
    "change_request",
    "sys_template",
    "sn_customerservice_case",
]
Mode = Literal["index", "search", "both"]
Format = Literal["pdf", "png", "jpg", "jpeg", "txt", "docx", "xlsx", "pptx", "md"]
VERSION = "1.1.0"


class ServiceNowPolicy(Payload):
    mode: Mode = "both"
    base: SysId | None = None
    publication: Publication = "knowledge"
    descendants: bool = False
    incremental: bool = False
    events: bool = False
    categories: list[SysId] = Field(default_factory=list, max_length=50)
    languages: list[Literal["fr", "en"]] = Field(
        default=["fr", "en"], min_length=1, max_length=2
    )
    destination: UUID | None = None
    files: bool = False
    interval: int = Field(default=15, ge=5, le=1440)
    profile: Name = "support-it"
    folders: list[UUID] = Field(default_factory=list, max_length=40)
    internal: bool = False
    imported: bool = False
    generation: bool = False
    advanced_answers: bool = False
    transport: Literal["private", "direct"] = "private"

    @model_validator(mode="after")
    def consistent(self) -> "ServiceNowPolicy":
        if (
            self.advanced_answers
            and not self.generation
            or self.publication != "knowledge"
            and self.files
        ):
            raise ValueError("Invalid publication or generation policy")
        return self


class Credential(Payload):
    client_id: Annotated[
        str,
        StringConstraints(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_.-]+$"),
    ]
    secret: SecretStr = Field(min_length=8, max_length=512)


class ServiceNowSettings(Payload):
    name: Name
    origin: Origin
    environment: Literal["dev", "test", "production"]
    policy: ServiceNowPolicy
    credentials: dict[Purpose, Credential] = Field(default_factory=dict)
    revision: int = Field(default=0, ge=0)


class Dispatch(Payload):
    installation: UUID
    request_id: SysId


class Command(Payload):
    revision: int = Field(ge=1)
    action: Literal[
        "simulate",
        "test_index",
        "test_search",
        "enable_index",
        "enable_search",
        "pause",
        "sync",
        "stop_search",
        "disable",
        "purge",
        "purge_missing",
        "revoke",
        "cancel",
    ]
    confirm: UUID | None = None


class Association(Payload):
    action: Literal["start", "complete", "unlink"]
    state: SecretStr | None = Field(default=None, max_length=100)
    code: SecretStr | None = Field(default=None, max_length=1024)


class LinkResult(Payload):
    url: str | None = None
    linked: bool = False


class MemberConnection(Payload):
    id: UUID
    name: str
    linked: bool


class Accounts(Payload):
    items: list[MemberConnection]


class Activity(Payload):
    id: UUID
    created: datetime
    action: str
    outcome: str
    amount: int
    milliseconds: int


class ServiceNowConnection(Payload):
    id: UUID
    name: str
    origin: str
    environment: str
    revision: int
    policy: ServiceNowPolicy
    configured: list[Purpose]
    importing: bool
    searching: bool
    suspended: bool
    read_checked: datetime | None
    return_checked: datetime | None
    next_sync: datetime | None
    last_sync: datetime | None
    last_poll: datetime | None
    sync_error: str | None
    poll_error: str | None
    documents: int
    published: int
    failed: int
    activity: list[Activity]


class Connector(Payload):
    id: Literal["servicenow"] = "servicenow"
    version: str = VERSION
    callback: str
    origins: list[str]
    connections: list[ServiceNowConnection]


class SelectionOption(Payload):
    id: SysId
    label: Name
    parent: SysId | None = None
    publication: Publication = "knowledge"


class Channels(Payload):
    classic: bool
    workspace: bool
    portal: bool
    workflow: bool
    virtual_agent: bool
    zing: bool
    answers: bool
    advanced_answers: bool


class Report(Payload):
    missing: int = 0
    confirmation: UUID | None = None
    channels: Channels | None = None
    connection: ServiceNowConnection | None = None
    bases: list[SelectionOption] = Field(default_factory=list)
    categories: list[SelectionOption] = Field(default_factory=list)
    events: bool = False
    estimate: int | None = None
    error: str | None = None


class Envelope(Payload):
    installation: UUID
    version: str
    instance: Origin
    environment: str
    subject: SysId


class Ticket(Payload):
    id: SysId
    subject: SysId
    binding: SysId
    action: Literal["retrieve", "answer", "display", "feedback"]
    profile: Name
    question: Question | None = None
    mode: AnswerMode = "fast"
    limit: int = Field(default=5, ge=1, le=8)
    locale: Literal["fr", "en"] = "fr"
    reference: UUID | None = None
    reason: Literal["useful", "unhelpful", "stale", "missing"] | None = None
    lease: SysId
    deadline: datetime

    @model_validator(mode="after")
    def operation(self) -> "Ticket":
        if (
            self.deadline.tzinfo is None
            or (self.mode != "fast" and self.action != "answer")
            or (
                self.action in ("retrieve", "answer")
                and (not self.question or self.reference)
                or self.action in ("display", "feedback")
                and (self.question or not self.reference)
                or (self.action == "feedback") != bool(self.reason)
            )
        ):
            raise ValueError("Invalid request")
        return self
