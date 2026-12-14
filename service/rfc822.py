"""Read the displayed message offline. Do not follow references or open embedded mail."""

import re
from email import policy
from email.message import EmailMessage, MIMEPart
from email.parser import BytesParser
from email.utils import parsedate_to_datetime

from service.correspondence import Enclosure, Envelope, visible

FORMATS = ("text/plain", "text/html")
SINGLE = (
    "Subject",
    "From",
    "Date",
    "Content-Type",
    "Content-Disposition",
    "Content-Transfer-Encoding",
    "Content-ID",
)
CHARSETS = {
    "us-ascii": "ascii",
    "ascii": "ascii",
    "utf-8": "utf-8-sig",
    "utf8": "utf-8-sig",
    "iso-8859-1": "latin-1",
    "iso-8859-15": "iso-8859-15",
    "windows-1252": "cp1252",
    "cp1252": "cp1252",
    "latin1": "latin-1",
}


def check(root: MIMEPart) -> None:
    todo = [(root, 0)]
    count = 0
    while todo:
        part, depth = todo.pop()
        count += 1
        if count > 100 or depth > 10 or len(part) > 100:
            raise ValueError("parser_limit")
        kind = part.get_content_type()
        if kind in {
            "multipart/encrypted",
            "application/pkcs7-mime",
            "application/x-pkcs7-mime",
        }:
            raise ValueError("encrypted")
        if part.defects or any(len(part.get_all(name, [])) > 1 for name in SINGLE):
            raise ValueError("invalid_file")
        for field in SINGLE:
            if getattr(part[field], "defects", ()):
                raise ValueError("invalid_file")
        if part.is_multipart():
            todo.extend((child, depth + 1) for child in part.iter_parts())


def content(part: MIMEPart) -> bytes:
    encoding = str(part.get("Content-Transfer-Encoding", "8bit")).strip().lower()
    if encoding not in {"7bit", "8bit", "binary", "quoted-printable", "base64"}:
        raise ValueError("invalid_file")
    if encoding == "quoted-printable" and re.search(
        r"=(?![0-9a-fA-F]{2}|\r?\n)", str(part.get_payload())
    ):
        raise ValueError("invalid_file")
    raw = part.get_payload(decode=True)
    if (
        not isinstance(raw, bytes)
        or part.defects
        or (encoding == "7bit" and not raw.isascii())
    ):
        raise ValueError("invalid_file")
    return raw


def select(part: MIMEPart, files: list[Enclosure]) -> MIMEPart | None:
    kind = part.get_content_type()
    if (
        part.get_content_disposition() == "attachment"
        or part.get_filename() is not None
        or kind.startswith("message/")
    ):
        if part.is_multipart() or kind.startswith("message/"):
            files.append(Enclosure(None, None, "unsupported_format"))
        else:
            try:
                files.append(Enclosure(part.get_filename(), content(part)))
            except ValueError:
                files.append(Enclosure(None, None))
        return None
    if kind in FORMATS:
        return part
    children = list(part.iter_parts())
    if not children:
        raise ValueError("invalid_file")
    if kind == "multipart/related":
        start = part.get_param("start")
        roots = (
            [c for c in children if c["Content-ID"] == start] if start else children[:1]
        )
        if (
            len(roots) != 1
            or part.get_param("type", roots[0].get_content_type())
            != roots[0].get_content_type()
        ):
            raise ValueError("invalid_file")
        return select(roots[0], files)
    if kind == "multipart/alternative":
        choices: list[tuple[MIMEPart, list[Enclosure]]] = []
        for child in children:
            local: list[Enclosure] = []
            candidate = select(child, local)
            if candidate is not None:
                choices.append((candidate, local))
        if not choices:
            raise ValueError("invalid_file")
        best, parts = min(
            choices, key=lambda entry: FORMATS.index(entry[0].get_content_type())
        )
        files.extend(parts)
        return best
    if kind == "multipart/signed" and len(children) == 2:
        return select(children[0], files)
    if kind != "multipart/mixed":
        raise ValueError("invalid_file")
    body = None
    for child in children:
        candidate = select(child, files)
        if candidate is not None:
            if body is not None:
                raise ValueError("invalid_file")
            body = candidate
    return body


def read(data: bytes) -> Envelope:
    root = BytesParser(_class=EmailMessage, policy=policy.default).parsebytes(data)
    if not isinstance(root, EmailMessage):
        raise TypeError("invalid_file")
    if root.get_unixfrom() is not None:
        raise ValueError("invalid_file")
    check(root)
    if (
        not (root["Subject"] or root["From"])
        or root.get_content_disposition() == "attachment"
    ):
        raise ValueError("invalid_file")
    subject = visible(str(root["Subject"]), 160) if root["Subject"] else None
    author = visible(str(root["From"]), 320) if root["From"] else None
    date = visible(str(root["Date"]), 100) if root["Date"] is not None else None
    sent = parsedate_to_datetime(date).isoformat() if date else None
    files: list[Enclosure] = []
    part = select(root, files)
    text = ""
    html = False
    if part is not None:
        charset = CHARSETS.get(part.get_content_charset("utf-8"))
        if not charset:
            raise ValueError("invalid_file")
        text = content(part).decode(charset)
        html = part.get_content_type() == "text/html"
    return Envelope(subject, author, date, sent, text, html, files)
