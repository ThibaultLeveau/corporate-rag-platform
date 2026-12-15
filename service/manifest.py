"""Validate manifests and read bounded archives before reserving any storage."""

import base64
import hashlib
import io
import struct
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import BoundedSemaphore
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, ValidationError, field_validator

from service import diagnostics, library
from service import schemas as s
from service.blocks import INLINE_SIZE, LARGE_FORMATS, MAX_BINARY_SIZE
from service.errors import Problem
from service.formats import ARCHIVES, BY_EXTENSION, available_archives, refusal
from service.quotas import MIB, BatchLimits

FORMATS = frozenset(BY_EXTENSION)
UNPACKERS = BoundedSemaphore(2)
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Content = Annotated[
    str, Field(min_length=4, max_length=11184812, json_schema_extra={"format": "byte"})
]
Source = Literal["files", "zip", "direct"]
ImportState = Literal[
    "waiting",
    "staged",
    "skipped",
    "rejected",
    "superseded",
    "pending",
    "indexing",
    "review",
    "ready",
    "failed",
]
ImportFilter = Literal["receiving", "processing", "attention", "completed"]


class AppliedLimits(s.Payload):
    """Bounds at one decision. Direct uploads have no batch size constraint."""

    file_mib: int = Field(
        ge=1, le=64, description="Organization limit per file at this step."
    )
    reader_mib: int | None = Field(
        ge=1,
        le=64,
        description="Format and transport ceiling, absent for unrecognized types.",
    )
    batch_mib: int | None = Field(ge=1, le=1024)
    batch_files: int | None = Field(ge=1, le=500)


def bounds(
    limits: BatchLimits,
    extension: str,
    *,
    direct: bool = False,
    inline: bool = False,
    container: bool = False,
) -> str:
    # Persist only the limits a contributor can already read. ImportLimits
    # also carries an owner-only quota and must never be serialized here.
    reader = None
    if container or extension in FORMATS:
        large = (container or extension in LARGE_FORMATS) and not (direct or inline)
        reader = (MAX_BINARY_SIZE if large else INLINE_SIZE) // MIB
    return AppliedLimits(
        file_mib=limits.file_mib,
        reader_mib=reader,
        batch_mib=None if direct else limits.batch_mib,
        batch_files=None if direct else limits.batch_files,
    ).model_dump_json()


class Entry(s.Payload):
    path: str = Field(min_length=1, max_length=1400)
    size: int = Field(ge=0, le=MAX_BINARY_SIZE, strict=True)
    sha256: Digest

    @field_validator("path")
    @classmethod
    def relative(cls, path: str) -> str:
        value = unicodedata.normalize("NFC", path)
        pieces = value.split("/")
        if (
            len(pieces) > 13
            or len(pieces[-1]) > 255
            or ":" in value
            or "\\" in value
            or any(unicodedata.category(c) in {"Cf", "Cc", "Cs"} for c in value)
            or any(
                p in {"", ".", ".."} or p != p.strip() or p.endswith(".")
                for p in pieces
            )
            or any(len(name) > 96 for name in pieces[:-1])
        ):
            raise ValueError("Invalid relative path")
        return value


class Target(s.Destination):
    # Preserve pre-0049 receipt fingerprints for requests without a restriction.
    preview_only: bool = Field(
        default_factory=bool,
        strict=True,
        exclude_if=lambda value: not value,
        description="Restrict every new file in this import to a published preview.",
    )
    request_id: UUID | None = None


class Manifest(Target):
    files: list[Entry] = Field(min_length=1, max_length=500)


class AddItems(s.Payload):
    files: list[Entry] = Field(min_length=1, max_length=500)


class ZipImport(Target):
    sha256: Digest
    content: Content


def archive_kind(name: str) -> str:
    for suffix in ARCHIVES:
        if name.lower().endswith("." + suffix):
            if suffix not in available_archives():
                raise Problem("dependency_missing", 503)
            return suffix
    raise Problem("unsupported_format", 422)


class ArchiveImport(Target):
    archive: Entry

    @field_validator("archive")
    @classmethod
    def container(cls, entry: Entry) -> Entry:
        if not entry.size or "/" in entry.path or excluded(entry.path):
            raise ValueError("Expected one non-empty archive")
        return entry


class Choice(s.Payload):
    action: Literal["publish", "copy", "replace", "skip", "retry"] = "publish"
    expected_document: UUID | None = None
    expected_latest: int | None = Field(default=None, ge=1, le=2147483647)
    content: Content | None = None

    def model_post_init(self, context: object) -> None:
        if (
            (self.expected_document is None) != (self.expected_latest is None)
            or (self.action == "replace") != (self.expected_document is not None)
            or (self.action in ("skip", "retry") and self.content is not None)
        ):
            raise ValueError("Invalid decision")


class ImportItem(s.Payload):
    cancellable: bool = False
    retryable: bool = False
    progress: diagnostics.Progress | None = None
    received_bytes: int = 0
    upload_id: UUID | None = None
    path: str
    size: int
    sha256: Digest
    position: int
    title: str
    state: ImportState
    error: str | None
    document_id: UUID | None
    version: int | None
    collision: Literal["duplicate", "title", "ambiguous", "batch"] | None
    existing_document: UUID | None
    existing_version: int | None
    existing_title: str | None
    replaceable: bool
    related_path: str | None
    excluded: bool = False
    identical: bool = False
    target_folder: UUID | None = None
    target_revision: int | None = None


class BatchInfo(s.Destination):
    preview_only: bool = Field(default_factory=bool, exclude_if=lambda value: not value)
    id: UUID
    created: datetime
    source: Source
    archive_format: str | None = None
    expanded: bool = False
    first_path: str
    total: int
    remaining: int
    processing: int
    ready: int
    review: int
    failed: int
    skipped: int
    status: ImportFilter


class BatchDetails(BatchInfo):
    items: list[ImportItem]
    appendable: bool = False


class ImportPage(s.Payload):
    items: list[BatchInfo]
    total: int
    limits: BatchLimits
    formats: list[str]
    large_formats: list[str]
    inline_mib: int
    archives: list[str]
    archive_mib: int


@dataclass
class Member:
    entry: Entry
    data: bytes | None


def unpack(data: ZipImport) -> list[Member]:
    try:
        raw = base64.b64decode(data.content, validate=True)
    except ValueError:
        raise Problem("invalid_file", 422) from None
    if len(raw) > 8388608:
        raise Problem("too_large", 413)
    if hashlib.sha256(raw).hexdigest() != data.sha256:
        raise Problem("checksum_mismatch", 422)
    if not UNPACKERS.acquire(blocking=False):
        raise Problem("rate_limit", 429)
    try:
        proc = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).with_name("unpack.py"))],
            check=False,
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=8,
            env={"PYTHONDONTWRITEBYTECODE": "1"},
        )
        if proc.returncode:
            raise Problem(
                {1: "invalid_file", 3: "encrypted"}.get(
                    proc.returncode, "parser_limit"
                ),
                422,
            )
        stream = io.BytesIO(proc.stdout)
        entries = []
        while prefix := stream.read(8):
            length, size = struct.unpack(">II", prefix)
            path = stream.read(length).decode()
            payload = stream.read(size)
            if len(payload) != size:
                raise Problem("invalid_file", 422)
            entry = Entry(
                path=path, size=size, sha256=hashlib.sha256(payload).hexdigest()
            )
            entries.append(Member(entry, payload))
        if not 1 <= len(entries) <= 500:
            raise Problem("invalid_file", 422)
        return entries
    except subprocess.SubprocessError:
        raise Problem("parser_limit", 422) from None
    except (ValueError, struct.error):
        raise Problem("invalid_file", 422) from None
    finally:
        UNPACKERS.release()


def upload(entry: Entry, content: str) -> s.Upload:
    try:
        file = s.Upload.model_validate(
            {
                "format": entry.path.rpartition(".")[2].lower(),
                "content": content,
                "sha256": entry.sha256,
            }
        )
    except ValidationError:
        raise Problem("invalid_file", 422) from None
    raw, _ = library.decode(file)
    if len(raw) != entry.size:
        raise Problem("checksum_mismatch", 422)
    return file


def excluded(path: str) -> bool:
    return any(
        piece.startswith((".", "~$"))
        or piece in {"__macosx", "thumbs.db", "desktop.ini"}
        or piece.endswith(("~", ".tmp", ".swp", ".part", ".crdownload"))
        for piece in path.casefold().split("/")
    )


def prepare(
    files: list[Member], depth: int, limits: BatchLimits
) -> list[dict[str, object]]:
    if (
        len(files) > limits.batch_files
        or sum(m.entry.size for m in files) > limits.batch_mib * 1024**2
    ):
        raise Problem("import_limit", 413)
    paths: set[str] = set()
    directories: dict[str, str] = {}
    rows = []
    for position, member in enumerate(files, 1):
        entry = member.entry
        pieces = entry.path.split("/")
        path = entry.path.casefold()
        if path in paths or path in directories:
            raise Problem("path_conflict", 422)
        for j in range(1, len(pieces)):
            parent = "/".join(pieces[:j])
            key = parent.casefold()
            if key in paths or directories.setdefault(key, parent) != parent:
                raise Problem("path_conflict", 422)
        paths.add(path)
        if depth + len(pieces) - 1 > 12:
            raise Problem("folder_depth", 409)
        title, _, ext = pieces[-1].rpartition(".")
        error = None
        ignored = excluded(entry.path)
        try:
            if entry.size > limits.file_mib * 1024**2:
                raise Problem("file_limit", 413)
            if (
                not entry.size
                or not title.strip()
                or title != title.strip()
                or len(title) > 96
            ):
                raise Problem("invalid_file", 422)
            if ext.lower() not in FORMATS:
                raise Problem(refusal(ext), 422)
            if entry.size > INLINE_SIZE and ext.lower() not in LARGE_FORMATS:
                raise Problem("file_limit", 413)
            if member.data is not None and not ignored:
                upload(entry, base64.b64encode(member.data).decode())
        except Problem as exc:
            error = exc.code
        if ignored:
            error = None
        staged = member.data if not error and not ignored else None
        rows.append(
            {
                "position": position,
                "admission": bounds(
                    limits, ext.lower(), inline=member.data is not None
                ),
                "path": entry.path,
                "title": (title or pieces[-1])[:96],
                "size": entry.size,
                "digest": bytes.fromhex(entry.sha256),
                "error": error,
                "staged": staged,
                "state": "skipped"
                if ignored
                else "rejected"
                if error
                else "staged"
                if staged
                else "waiting",
            }
        )
    return rows
