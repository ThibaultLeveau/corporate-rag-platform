"""Translate a bounded clipboard fragment into an inert subset of article Markdown."""

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urlsplit

from pydantic import Field

from service import edition, markup
from service import schemas as s
from service.segments import bounded, clean


class Clipboard(s.Payload):
    html: str = Field(min_length=1, max_length=edition.MAX_SOURCE)


class PasteResult(s.Payload):
    markdown: str = Field(min_length=1, max_length=edition.MAX_SOURCE)
    filtered: bool


@dataclass
class Node:
    tag: str
    children: list["Node | str"] = field(default_factory=list)
    link: str = ""
    hidden: bool = False
    word_list: bool = False
    marker: bool = False
    bold: bool = False
    italic: bool = False

    def text(self) -> str:
        return "".join(
            child if isinstance(child, str) else child.text() for child in self.children
        )


def link(value: str) -> str:
    if len(value) > 2048 or re.search(r'[\s\x00-\x1f<>\\()"\[\]]', value):
        return ""
    try:
        target = urlsplit(value)
        if (
            target.scheme == "https"
            and target.hostname
            and target.username is None
            and target.password is None
        ):
            return value
    except ValueError:
        pass
    return ""


def escaped(value: str) -> str:
    plain = re.sub(r"\s+", " ", value)
    # Pasted characters must not create active Markdown tokens.
    plain = plain.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # Stop automatic URL detection in Markdown readers while preserving
    # the visible text. Only a checked HTML anchor can introduce a link.
    plain = plain.replace("://", "&#58;//")
    return re.sub(r"([\\`*_[\]|#~])", r"\\\1", plain)


def code(value: str, multiline: bool) -> str:
    size = max((len(run) for run in re.findall(r"`+", value)), default=0)
    fence = "`" * max(3 if multiline else 1, size + 1)
    if multiline:
        return "\n\n" + fence + "\n" + value.rstrip("\n") + "\n" + fence + "\n\n"
    return fence + " " + value.replace("\n", " ") + " " + fence


def table(node: Node) -> str:
    rows: list[list[str]] = []

    def visit(parent: Node) -> None:
        for row in parent.children:
            if isinstance(row, str):
                continue
            if row.tag in ("thead", "tbody", "tfoot"):
                visit(row)
            if row.tag == "tr":
                cells = [
                    " ".join(render(cell).split())
                    for cell in row.children
                    if isinstance(cell, Node) and cell.tag in {"th", "td"}
                ]
                if cells:
                    rows.append(cells)

    visit(node)
    if not rows:
        return ""
    width = len(rows[0])
    if width > 100 or any(len(row) != width for row in rows):
        raise ValueError("invalid_file")
    rows.insert(1, ["---"] * width)
    return "\n\n" + "\n".join("| " + " | ".join(row) + " |" for row in rows) + "\n\n"


def render(node: Node) -> str:
    tag = node.tag
    if tag in {"pre", "code"}:
        return code(node.text(), tag == "pre")
    if tag == "br":
        return "  \n"
    if tag == "hr":
        return "\n\n---\n\n"
    if tag == "table":
        return table(node)
    if tag in {"ol", "ul"}:
        items = [x for x in node.children if isinstance(x, Node) and x.tag == "li"]
        return (
            "\n\n"
            + "\n".join(
                (f"{i}. " if tag == "ol" else "- ")
                + render(item).strip().replace("\n", "\n    ")
                for i, item in enumerate(items, 1)
            )
            + "\n\n"
        )
    parts: list[str] = []
    marker = ""
    previous_list = False
    for part in node.children:
        if isinstance(part, str):
            if previous_list and not part.strip():
                continue
            parts.append(escaped(part))
            previous_list = False
        elif part.marker:
            marker = part.text().strip()
        elif part.word_list:
            parts.extend(["\n" if previous_list else "\n\n", render(part)])
            previous_list = True
        else:
            if previous_list:
                parts.append("\n\n")
            parts.append(render(part))
            previous_list = False
    # Merge adjacent block separators without editing whitespace inside code.
    compact: list[str] = []
    for chunk in parts:
        if compact and compact[-1].endswith("\n\n"):
            chunk = chunk.lstrip()
        if chunk:
            compact.append(chunk)
    value = "".join(compact)
    stripped = value.strip()
    if not stripped:
        return " " if value else ""
    if node.word_list:
        number = re.match(r"^(\d{1,5})[.)]", marker)
        return (number[1] + ". " if number else "- ") + stripped
    if tag in markup.HEADINGS:
        return "\n\n" + "#" * int(tag[-1]) + " " + stripped + "\n\n"
    if tag == "blockquote":
        return "\n\n> " + stripped.replace("\n", "\n> ") + "\n\n"
    if node.link or node.bold or node.italic:
        tokens = ("**" if node.bold else "") + ("*" if node.italic else "")
        result = tokens + stripped + tokens
        if node.link:
            result = "[" + result + "](" + node.link + ")"
        value = (
            (" " if value[0].isspace() else "")
            + result
            + (" " if value[-1].isspace() else "")
        )
    if tag in markup.BLOCKS:
        return "\n\n" + value.strip() + "\n\n"
    return value


class Converter(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [("", self.root)]
        self.filtered = False
        self.elements = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.elements += 1
        if self.elements > 12000 or len(self.stack) > 64 or len(attrs) > 256:
            raise ValueError("parser_limit")
        props = {key: (value or "") for key, value in attrs}
        style = re.sub(r"\s+", "", props.get("style", "")).lower()
        parent = self.stack[-1][1]
        hidden = (
            parent.hidden
            or tag in markup.IGNORE
            or tag
            in {
                "img",
                "picture",
                "video",
                "audio",
                "math",
                "xml",
                "del",
                "v:shape",
                "v:imagedata",
            }
            or "hidden" in props
            or props.get("aria-hidden", "").lower() == "true"
            or re.search(
                r"(?:^|;)(?:opacity:0(?:\.0+)?|font-size:0(?:px|pt)?)(?:!important)?(?:;|$)",
                style,
            )
            is not None
            or any(
                rule in style
                for rule in (
                    "display:none",
                    "visibility:hidden",
                    "mso-hide:all",
                )
            )
        )
        if hidden or style or any(k.startswith("on") for k in props):
            self.filtered = True
        node = Node(tag, hidden=hidden)
        if not hidden:
            classes = props.get("class", "").lower().split()
            heading = re.search(r"\bmso(?:heading|titre)([1-6])\b", " ".join(classes))
            if tag == "p" and heading:
                node.tag = "h" + heading[1]
            node.word_list = tag == "p" and (
                "mso-list:" in style
                or any(c.startswith("msolistparagraph") for c in classes)
            )
            node.marker = "mso-list:ignore" in style
            node.bold = (
                tag in {"strong", "b"}
                or "font-weight:bold" in style
                or "font-weight:700" in style
            )
            node.italic = tag in {"em", "i"} or "font-style:italic" in style
            if tag == "a":
                node.link = link(props.get("href", ""))
                if not node.link:
                    self.filtered = True
            if tag in {"th", "td"} and (
                props.get("rowspan", "1") != "1" or props.get("colspan", "1") != "1"
            ):
                raise ValueError("invalid_file")
            if tag == "table" and any(name == "table" for name, _ in self.stack):
                raise ValueError("invalid_file")
            parent.children.append(node)
        if tag not in markup.VOID:
            self.stack.append((tag, node))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        parent = self.stack[-1][1]
        if not parent.hidden:
            parent.children.append(data)


def convert(html: str) -> PasteResult:
    if len(html) > edition.MAX_SOURCE:
        raise ValueError("parser_limit")
    parser = Converter()
    parser.feed(clean(html))
    parser.close()
    markdown = render(parser.root).strip()
    if not markdown:
        raise ValueError("no_text")
    if len(markdown) > edition.MAX_SOURCE:
        raise ValueError("parser_limit")
    # Apply the same parser and content restrictions as publication.
    bounded(edition.chunks(edition.pack(markdown, {})))
    return PasteResult(markdown=markdown, filtered=parser.filtered)
