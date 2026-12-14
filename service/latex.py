"""Read a static subset of LaTeX using explicit lists of supported commands."""

import unicodedata
from collections.abc import Iterator

from service.blocks import Chunk, Lines, WordRole
from service.latex_tokens import CLASSES, Reader
from service.word_blocks import Paragraph, ordered

HEADINGS = {
    "\\part": 1,
    "\\chapter": 2,
    "\\section": 3,
    "\\subsection": 4,
    "\\subsubsection": 5,
    "\\paragraph": 6,
    "\\subparagraph": 7,
}
GROUPS = {"quote", "quotation", "center", "abstract", "flushleft", "flushright"}
LISTS = {"enumerate", "itemize", "description"}
STRUCTURE = set(HEADINGS) | {
    r"\begin",
    r"\end",
    r"\item",
    r"\par",
    r"\maketitle",
    r"\[",
    r"\newpage",
    r"\clearpage",
    r"\tableofcontents",
}
FORMATTING = {
    r"\textbf",
    r"\textit",
    r"\emph",
    r"\texttt",
    r"\textsf",
    r"\textrm",
    r"\textsc",
    r"\textnormal",
    r"\underline",
    r"\textsl",
    r"\textup",
    r"\mbox",
    r"\textmd",
    r"\text",
}
LITERALS = {
    **{"\\" + ch: ch for ch in r"%_$&#{} "},
    r"\LaTeX": "LaTeX",
    r"\TeX": "TeX",
    r"\\": "\n",
    r"\newline": "\n",
    r"\textbackslash": "\\",
    r"\ldots": "…",
    r"\dots": "…",
    r"\euro": "€",
    r"\texteuro": "€",
    r"\oe": "œ",
    r"\OE": "Œ",
    r"\ss": "ß",
    r"\ae": "æ",
    r"\,": " ",
    r"\;": " ",
    r"\quad": " ",
    r"\qquad": " ",
    r"\enspace": " ",
    r"\noindent": "",
    r"\enskip": " ",
    r"\textendash": "–",
    r"\textemdash": "—",
}
ACCENTS = {
    "\\'": "\u0301",
    "\\\x60": "\u0300",
    r"\^": "\u0302",
    r"\c": "\u0327",
    '\\"': "\u0308",
    r"\~": "\u0303",
}
MATH = {
    "\\" + name
    for name in [
        "frac",
        "tfrac",
        "dfrac",
        "sqrt",
        "times",
        "div",
        "pm",
        "mp",
        "approx",
        "le",
        "leq",
        "ge",
        "geq",
        "ne",
        "neq",
        "sim",
        "equiv",
        "left",
        "right",
        "big",
        "Big",
        "bigg",
        "Bigg",
        "cdot",
        "circ",
        "sin",
        "cos",
        "tan",
        "exp",
        "ln",
        "log",
        "lim",
        "sum",
        "prod",
        "int",
        "min",
        "max",
        "in",
        "notin",
        "to",
        "infinity",
        "infty",
        "partial",
        "delta",
        "Delta",
        "alpha",
        "beta",
        "gamma",
        "Gamma",
        "epsilon",
        "lambda",
        "theta",
        "phi",
        "pi",
        "rho",
        "sigma",
        "Sigma",
        "omega",
        "Omega",
        "mu",
        "tau",
        "chi",
        "eta",
        "nu",
        "vec",
        "bar",
        "hat",
        "dot",
        "ddot",
        "mathrm",
        "mathbf",
        "mathit",
        "mathbb",
        "mathcal",
        "operatorname",
        "text",
        "ldots",
        "cdots",
        "dots",
        "quad",
        "qquad",
        "enspace",
        "rightarrow",
        "Rightarrow",
        "iff",
        "implies",
        "forall",
        "exists",
        "mathsf",
        "overline",
        "underline",
        "binom",
    ]
} | {r"\,", r"\!", r"\;", r"\:", r"\%", r"\{", r"\}", r"\_", r"\ ", r"\$"}
DISPLAY = {"equation", "equation*", "displaymath"}


class Source(Reader):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.notes: list[Paragraph] = []
        self.title: Paragraph | None = None
        self.kind = ""
        self.blocks: list[Paragraph] = []

    def span(self, start: int) -> Lines:
        end = self.index - 1
        while end > start and self.parts[end].value.isspace():
            end -= 1
        return Lines(start=self.parts[start].line, end=self.parts[end].line)

    def push(
        self,
        start: int,
        body: str,
        role: WordRole = "paragraph",
        level: int | None = None,
    ) -> None:
        if not body.strip():
            if role != "paragraph" or self.notes:
                raise ValueError("invalid_file")
            return
        self.blocks.append(Paragraph(body, role, level, self.span(start)))
        self.blocks.extend(self.notes)
        self.notes.clear()
        if len(self.blocks) > 1200:
            raise ValueError("parser_limit")

    def preamble(self) -> None:
        self.skip()
        self.expect(r"\documentclass")
        self.options()
        self.kind = self.name()
        if self.kind not in CLASSES:
            raise ValueError("invalid_file")
        while True:
            self.skip()
            start = self.index
            token = self.pop()
            if token == r"\begin":
                if self.name() != "document":
                    raise ValueError("invalid_file")
                return
            if token == r"\usepackage":
                self.package()
            elif token == r"\title":
                value = self.group(False)
                if not value or self.title is not None:
                    raise ValueError("invalid_file")
                self.title = Paragraph(value, "heading", 1, self.span(start))
            elif token == r"\author":
                self.group(False)
            elif token == r"\date":
                # A dynamic date in the preamble is never evidence.
                self.skip()
                self.expect("{")
                self.skip()
                if self.take(r"\today"):
                    self.skip()
                else:
                    self.phrase(False, stop="}")
                self.expect("}")
            else:
                raise ValueError("invalid_file")

    def formula(self, close: str) -> str:
        raw = []
        depth = 0
        while not self.take(close):
            item = self.pop()
            depth += int(item == "{") - int(item == "}")
            if (
                depth < 0
                or item in ("$", "#", "&")
                or item.startswith("\\")
                and item not in MATH
            ):
                raise ValueError("invalid_file")
            raw.append(item)
        expr = " ".join("".join(raw).split())
        if depth or not expr:
            raise ValueError("invalid_file")
        return expr

    def group(self, notes: bool) -> str:
        self.skip()
        self.expect("{")
        value = self.phrase(notes, stop="}")
        self.expect("}")
        return value

    def render(self, token: str, notes: bool) -> str:
        if token in FORMATTING:
            return self.group(notes)
        if token in LITERALS:
            return LITERALS[token]
        if token in ACCENTS:
            self.skip()
            braced = self.peek() == "{"
            accent = self.group(False) if braced else self.pop()
            if not accent.isalpha() or braced and len(accent) != 1:
                raise ValueError("invalid_file")
            return unicodedata.normalize("NFC", accent[0] + ACCENTS[token]) + accent[1:]
        if token == r"\label":
            self.name()
            return ""
        if token == r"\footnote" and notes:
            start = self.index - 1
            body = self.group(False)
            if not body:
                raise ValueError("invalid_file")
            self.notes.append(Paragraph(body, "footnote", lines=self.span(start)))
            return ""
        if token == r"\(":
            return r"\(" + self.formula(r"\)") + r"\)"
        if token == "$":
            if self.take("$"):
                body = self.formula("$")
                self.expect("$")
                return body
            return "$" + self.formula("$") + "$"
        if token == "~":
            return " "
        if token == "{":
            body = self.phrase(notes, stop="}")
            self.expect("}")
            return body
        if token.startswith("\\") or token in {"}", "_", "^", "#", "&"}:
            raise ValueError("invalid_file")
        return token

    def phrase(self, notes: bool, stop: str = "") -> str:
        parts = []
        while (item := self.peek()) and item != stop:
            if item in STRUCTURE:
                break
            if item.isspace():
                if self.space():
                    break
                parts.append(" ")
            else:
                parts.append(self.render(self.pop(), notes))
        return "".join(parts).strip()

    def heading(self, start: int, command: str) -> None:
        if command == r"\chapter" and self.kind == "article":
            raise ValueError("invalid_file")
        self.take("*")
        self.skip()
        if self.take("["):
            self.phrase(False, stop="]")
            self.expect("]")
        title = self.group(True)
        self.push(start, title, "heading", HEADINGS[command])

    def environment(self, start: int, depth: int, level: int) -> None:
        name = self.name()
        if name in GROUPS | LISTS:
            self.read(name, depth + 1, level + int(name in LISTS))
        elif name in DISPLAY:
            body = self.formula(r"\end")
            if self.name() != name:
                raise ValueError("invalid_file")
            self.push(start, body)
        else:
            raise ValueError("invalid_file")

    def read(self, name: str = "document", depth: int = 0, level: int = 0) -> None:
        if depth > 16 or level > 10:
            raise ValueError("parser_limit")
        waiting = name in LISTS
        while True:
            self.skip()
            start = self.index
            cmd = self.peek()
            if not cmd or (waiting and cmd != r"\item"):
                raise ValueError("invalid_file")
            if self.take(r"\end"):
                if self.name() != name:
                    raise ValueError("invalid_file")
                return
            if self.take(r"\begin"):
                self.environment(start, depth, level)
            elif self.take(r"\label"):
                self.name()
            elif cmd in HEADINGS:
                self.heading(start, self.pop())
            elif self.take(r"\item"):
                if name not in LISTS:
                    raise ValueError("invalid_file")
                waiting = False
                self.skip()
                label = ""
                if self.take("["):
                    label = self.phrase(False, stop="]") + " "
                    self.expect("]")
                self.push(start, label + self.phrase(True), "list", level)
            elif self.take(r"\["):
                self.push(start, self.formula(r"\]"))
            elif self.take(r"\maketitle"):
                if self.title is None:
                    raise ValueError("invalid_file")
                self.blocks.append(self.title)
                self.title = None
            elif cmd in {r"\par", r"\clearpage", r"\newpage", r"\tableofcontents"}:
                self.pop()
            else:
                self.push(start, self.phrase(True))
            if self.index == start:
                raise ValueError("invalid_file")


def chunks(text: str) -> Iterator[Chunk]:
    source = Source(text)
    source.preamble()
    source.read()
    source.skip()
    if source.peek():
        raise ValueError("invalid_file")
    for item in ordered(source.blocks):
        assert isinstance(item, Chunk)
        yield item
