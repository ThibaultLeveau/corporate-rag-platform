"""One exact Knowledge rendering per published revision, for import and for reads."""

import hashlib
import re
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import PurePath
from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter, ValidationError, field_validator

from service.errors import Problem
from service.schemas import Name, Payload
from service.servicenow.models import Format, Publication, ServiceNowPolicy, SysId
from service.servicenow.transport import KNOWLEDGE, Client, Row, object_response
from service.servicenow.windows import Progress, stamp


class Record(Payload):
    sys_id: SysId
    family: SysId
    number: Annotated[str, Field(pattern=r"^KB[0-9]{4,20}$")]
    revision: Annotated[str, Field(pattern=r"^[0-9]+(?:\.[0-9]+)?$")]
    base: SysId
    category: SysId | None
    ancestors: list[SysId] = Field(default_factory=list, max_length=20)
    publication: Publication = "knowledge"
    source: SysId | None = None
    language: Literal["fr", "en"]
    state: Literal["published"]
    updated: datetime
    until: datetime | None

    @field_validator("updated", "until")
    @classmethod
    def absolute(cls, value: datetime | None) -> datetime | None:
        if value and not value.tzinfo:
            raise ValueError("Missing timezone")
        return value

    def eligible(self, policy: ServiceNowPolicy) -> bool:
        return bool(
            self.base == policy.base
            and self.publication == policy.publication
            and (
                (self.publication == "knowledge" and not self.source)
                or (
                    self.publication != "knowledge"
                    and self.source
                    and self.until
                    and not policy.files
                )
            )
            and (
                not policy.categories
                or self.category in policy.categories
                or policy.descendants
                and self.category
                and set(policy.categories).intersection(self.ancestors)
            )
            and self.language in policy.languages
            and (not self.until or self.until > datetime.now(UTC))
        )


class Page(BaseModel):
    items: list[Record] = Field(max_length=24)
    cursor: SysId | None
    complete: bool

    def validate_page(self, client: Client, cursor: str) -> None:
        ids = [record.sys_id for record in self.items]
        if (
            self.complete != (self.cursor is None)
            or self.cursor
            and self.cursor <= cursor
            or sorted(set(ids)) != ids
            or any(i <= cursor or self.cursor and i > self.cursor for i in ids)
            or any(not item.eligible(client.policy) for item in self.items)
        ):
            raise Problem("sn_incomplete", 502)


class File(BaseModel):
    sys_id: SysId
    file_name: Name
    size_bytes: int = Field(gt=0, le=8388608)
    state: str


class Rendering(BaseModel):
    sys_id: SysId
    number: str
    language: str
    short_description: str = Field(min_length=1, max_length=512)
    content: str = Field(min_length=1, max_length=1048576)
    attachments: list[File] = Field(default_factory=list, max_length=12)
    embedded_content: list[File] = Field(default_factory=list, max_length=12)


class Text(HTMLParser):
    """Only keep text. Attributes, remote URLs and executable elements never enter a file."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.ignored: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {
            "script",
            "style",
            "iframe",
            "template",
            "object",
            "svg",
            "noscript",
        }:
            self.ignored.append(tag)
        if self.ignored:
            return
        if tag in {
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "p",
            "pre",
            "tr",
            "div",
            "li",
            "br",
            "blockquote",
        }:
            self.parts.append("\n")
        if tag in {"td", "th"}:
            self.parts.append(" | ")
        if tag == "li":
            self.parts.append("• ")

    def handle_endtag(self, tag: str) -> None:
        if self.ignored and self.ignored[-1] == tag:
            self.ignored.pop()
        elif not self.ignored and tag in {
            "p",
            "pre",
            "tr",
            "div",
            "li",
            "code",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
        }:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.ignored:
            self.parts.append(data)


def inventory(client: Client, cursor: str = "") -> Page:
    policy = client.policy
    window = Progress.model_validate(client.row.get("checkpoint") or {})
    result = client.call(
        "inventory",
        publication=policy.publication,
        descendants=policy.descendants,
        after=stamp(window.lower),
        through=stamp(window.upper),
        cursor=cursor,
        base=policy.base,
        categories=policy.categories,
        languages=policy.languages,
    )
    page = Page.model_validate(result)
    page.validate_page(client, cursor)
    if any(
        (window.lower and r.updated < window.lower)
        or (window.upper and r.updated > window.upper)
        for r in page.items
    ):
        raise Problem("sn_incomplete", 502)
    return page


def article(client: Client, record: Record) -> Rendering:
    data = object_response(client.send(KNOWLEDGE + record.sys_id))
    result = data.get("result", data)
    if isinstance(result, dict) and isinstance(result.get("article"), dict):
        result = result["article"]
    item = Rendering.model_validate(result)
    if (item.sys_id, item.language, item.number) != (
        record.sys_id,
        record.language,
        record.number,
    ) or not record.eligible(client.policy):
        raise Problem("sn_revision", 502)
    return item


def file_bytes(client: Client, record: Record, file: File) -> bytes:
    if file.state != "available":
        raise Problem("sn_file", 502)
    raw = client.send(KNOWLEDGE + record.sys_id + "/attachments/" + file.sys_id)
    if len(raw) != file.size_bytes:
        raise Problem("sn_file", 502)
    return raw


def attachments(rendering: Rendering) -> dict[str, File]:
    return {f.sys_id: f for f in (*rendering.attachments, *rendering.embedded_content)}


class Extension(BaseModel):
    value: Format


def file_format(file: File) -> Format:
    return Extension.model_validate(
        {"value": PurePath(file.file_name).suffix.lower()[1:]}
    ).value


def content(item: Rendering) -> tuple[str, bytes]:
    parser = Text()
    parser.feed(item.content)
    parser.close()
    body = re.sub(r"\n{3,}", "\n\n", "".join(parser.parts)).strip()
    if not body:
        raise Problem("sn_empty", 502)
    title = " ".join((item.number + " · " + item.short_description).split())[:96]
    return title, body.encode()


def fingerprint(item: Rendering) -> str:
    # Varying block rights can change the body without changing sys_updated_on.
    return hashlib.sha256(
        item.model_dump_json(exclude={"attachments", "embedded_content"}).encode()
    ).hexdigest()


def proven(client: Client, subject: str, documents: list[Row]) -> list[object]:
    if len(documents) > 24:
        raise Problem("sn_budget", 503)
    ids = {d["source"]["record"]["sys_id"] for d in documents}
    data = client.call(
        "check",
        ids=sorted(ids),
        publication=client.policy.publication,
        descendants=client.policy.descendants,
    )
    if data["context"]["subject"] != subject:
        raise Problem("sn_identity", 403)
    records = {
        r.sys_id: r
        for r in TypeAdapter(list[Record]).validate_python(data.get("items"))
    }
    allowed: list[object] = []
    cache: dict[str, Rendering] = {}
    for doc in documents:
        meta = doc["source"]
        record = records.get(meta["record"]["sys_id"])
        if (
            not record
            or record != Record.model_validate(meta["record"])
            or not record.eligible(client.policy)
        ):
            continue
        try:
            if record.sys_id not in cache:
                cache[record.sys_id] = article(client, record)
            item = cache[record.sys_id]
            if fingerprint(item) != meta["rendering"]:
                continue
            if meta["file"]:
                file = attachments(item).get(meta["file"]["sys_id"])
                if (
                    not file
                    or file.model_dump() != meta["file"]
                    or hashlib.sha256(file_bytes(client, record, file)).hexdigest()
                    != meta["sha256"]
                ):
                    continue
            allowed.append(doc["id"])
        except (Problem, ValidationError) as error:
            if isinstance(error, Problem) and error.code not in (
                "sn_denied",
                "sn_missing",
                "sn_file",
                "sn_revision",
            ):
                raise
    return allowed
