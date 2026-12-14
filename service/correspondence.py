"""Bind every passage to one message and one original MIME or storage part."""

from collections.abc import Iterator
from dataclasses import dataclass

from pydantic import ValidationError

from service import formats, plain_text, signatures, web_content
from service.blocks import (
    CaptureSettings,
    Cell,
    Chunk,
    FileType,
    MailAttachment,
    MailFailure,
    MailOrigin,
    Section,
)
from service.errors import Problem
from service.segments import MAX_CHARS, MAX_PASSAGES, Block, bounded, clean, split
from service.xml_tree import UNSAFE


@dataclass(frozen=True)
class Enclosure:
    name: str | None
    content: bytes | None
    error: str = "invalid_file"


@dataclass(frozen=True)
class Envelope:
    subject: str | None
    author: str | None
    date: str | None
    sent: str | None
    body: str
    html: bool
    files: list[Enclosure]


def visible(value: str, limit: int) -> str:
    if UNSAFE.search(value) or "\ufffd" in value or "\n" in value or "\r" in value:
        raise ValueError("invalid_file")
    value = clean(value).strip()
    if not value or len(value) > limit:
        raise ValueError("parser_limit" if value else "invalid_file")
    return value


def file_bytes(file: Enclosure) -> tuple[str, FileType, bytes]:
    if file.content is None:
        raise ValueError(file.error)
    name = visible(file.name or "", 255)
    if any(c in name for c in "/\\:") or name.startswith(".") or name != file.name:
        raise ValueError("invalid_file")
    extension = name.rpartition(".")[2].lower() if "." in name else ""
    rule = formats.BY_EXTENSION.get(extension)
    if not rule or extension in {"eml", "msg", "mbox"}:
        raise ValueError(formats.refusal(extension))
    fmt = next(item for item in rule.extensions if item == extension)
    raw = file.content
    signatures.validate_signature(fmt, raw[:64], has_null=b"\0" in raw)
    return name, fmt, raw


def messages(fmt: str, data: bytes) -> Iterator[Envelope]:
    if fmt == "eml":
        from service import rfc822

        yield rfc822.read(data)
    elif fmt == "msg":
        from service import outlook

        yield outlook.read(data)
    elif fmt == "mbox":
        from service import mbox

        yield from mbox.messages(data)
    else:
        raise ValueError("invalid_file")


def chunks(fmt: str, data: bytes, settings: CaptureSettings) -> Iterator[Chunk]:
    pages = settings.page_limit
    files = 0
    for number, mail in enumerate(messages(fmt, data), 1):
        files += len(mail.files)
        if files > 64:
            raise ValueError("parser_limit")
        scanned: set[tuple[int, int | None]] = set()
        for chunk in message_chunks(mail, number, limited(settings, pages)):
            region = chunk.region
            if (
                region
                and region.confidence is not None
                and region.mail
                and region.mail.attachment
            ):
                scanned.add((region.mail.attachment.number, chunk.page))
            yield chunk
        pages -= len(scanned)


def limited(settings: CaptureSettings, pages: int) -> CaptureSettings:
    return settings.model_copy(
        update={"page_limit": max(1, pages), "enabled": settings.enabled and pages > 0}
    )


def preview_part(
    fmt: str, data: bytes, message: int, number: int
) -> tuple[FileType, bytes]:
    mail = next(
        (m for pos, m in enumerate(messages(fmt, data), 1) if pos == message), None
    )
    if mail is None or not 1 <= number <= len(mail.files):
        raise ValueError("invalid_file")
    _, kind, raw = file_bytes(mail.files[number - 1])
    return kind, raw


def attachment(
    file: Enclosure, number: int, settings: CaptureSettings
) -> tuple[MailAttachment, list[Chunk]]:
    name, fmt, raw = file_bytes(file)
    if fmt == "pdf":
        from service.pdf_regions import read_pdf

        pieces = read_pdf(raw, settings, complete=True)
    else:
        from service.extract import chunks

        pieces = chunks(fmt, raw, settings)
    return MailAttachment(number=number, name=name, format=fmt), bounded(pieces)


def refusal(number: int, error: Exception) -> MailFailure:
    # Never surface an exception string or a rejected filename in the API.
    if isinstance(error, ImportError):
        return MailFailure(number=number, reason="dependency_missing")
    if isinstance(error, (Problem, ValueError)):
        try:
            return MailFailure.model_validate({"number": number, "reason": str(error)})
        except ValidationError:
            pass
    return MailFailure(number=number, reason="invalid_file")


def mark(items: list[Chunk], origin: MailOrigin) -> Iterator[Chunk]:
    for pos, chunk in enumerate(items, 1):
        location = chunk.location
        if location is None:
            location = Section(
                block=pos, heading=0, path=[], role="paragraph", mail=origin
            )
        else:
            location = location.model_copy(update={"mail": origin})
            if isinstance(location, Cell) and location.region:
                location = location.model_copy(
                    update={
                        "region": location.region.model_copy(update={"mail": origin})
                    }
                )
        yield chunk.model_copy(update={"location": location})


def message_chunks(
    mail: Envelope, number: int, settings: CaptureSettings
) -> Iterator[Chunk]:
    if len(mail.files) > 24:
        raise ValueError("parser_limit")
    if UNSAFE.search(mail.body) or "\ufffd" in mail.body:
        raise ValueError("invalid_file")
    body = (
        bounded(
            web_content.html(mail.body) if mail.html else plain_text.chunks(mail.body),
            allow_empty=True,
        )
        if mail.body.strip()
        else []
    )
    count = len(body)
    total = sum(len(c.body) for c in body)
    skipped: list[MailFailure] = []
    accepted: list[tuple[MailAttachment, list[Chunk]]] = []
    pages = settings.page_limit
    for i, file in enumerate(mail.files, 1):
        try:
            info, items = attachment(
                file,
                i,
                limited(settings, pages),
            )
        except (MemoryError, RecursionError) as error:
            raise ValueError("parser_limit") from error
        except Exception as error:  # noqa: BLE001 - malformed attachments cannot supply a partial proof
            skipped.append(refusal(i, error))
            continue
        count += len(items)
        total += sum(len(c.body) for c in items)
        if count > MAX_PASSAGES or total > MAX_CHARS:
            raise ValueError("parser_limit")
        pages -= len(
            {c.page for c in items if c.region and c.region.confidence is not None}
        )
        accepted.append((info, items))
    if not count:
        raise ValueError(skipped[0].reason if skipped else "no_text")
    origin = MailOrigin(
        message=number,
        part="header",
        subject=mail.subject,
        author=mail.author,
        sent=mail.sent,
        skipped=skipped,
    )
    header = "\n".join(
        field for field in (mail.subject, mail.author, mail.date) if field
    )
    if header:
        yield from mark(list(split(Block(header, mail.subject))), origin)
    yield from mark(body, origin.model_copy(update={"part": "body"}))
    for info, items in accepted:
        yield from mark(
            items, origin.model_copy(update={"part": "attachment", "attachment": info})
        )
