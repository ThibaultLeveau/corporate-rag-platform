"""One source and one independently located fact per advertised document suffix."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import get_args

from service import schemas as s
from service.blocks import Cell, Region, Section
from service.formats import IMAGE_TYPES, FileType
from tests import excel, office, price_book, xlsb
from tests.corpus import pdf
from tests.ocr_checks import encode, page
from tests.test_data_paths import POINTER, VALUE
from tests.test_data_paths import POSITIONS as DATA_LINES
from tests.test_dita_sources import TARGET as TOPICS
from tests.test_presentations import deck
from tests.test_source_code import POSITIONS as CODE_LINES
from tests.test_word_sources import EN, FR, PATH, PROOF, document
from tests.test_xml_sources import TARGET as XML_ELEMENT

PRICE = ("Quel est le tarif Pro 2026 ?", "What is the Pro price for 2026?")
FRANCE = (
    "Quel est le tarif Pro France 2026 ?",
    "What is the Pro France price for 2026?",
)
DELAY = ("Quel délai pour un incident P1 ?", "What is the P1 incident delay?")
DIAGRAMS = {"svg": (1, "fr-escalation"), "drawio": (2, "response"), "vsdx": (2, "5")}
MAIL = ("eml", "msg", "mbox")
WORD_FORMATS = ("docx", "doc", "odt", "rtf", "pages")
MARKUP = (
    "txt",
    "md",
    "html",
    "htm",
    "xhtml",
    "adoc",
    "asciidoc",
    "rst",
    "tex",
    "latex",
    "epub",
)
DATA = Path(__file__).with_name("data")


@dataclass(frozen=True)
class Case:
    family: str
    extension: str
    content: bytes
    questions: tuple[str, str] = (FR, EN)

    def supports(self, source: s.Passage) -> bool:
        loc = source.location
        if isinstance(loc, Section):
            return self.section(loc, source.body)
        if isinstance(loc, Cell):
            return self.cell(loc)
        if isinstance(loc, Region):
            return self.region(loc, source)
        return False

    def region(self, loc: Region, source: s.Passage) -> bool:
        fmt = self.extension
        if fmt in DIAGRAMS:
            return (source.page, loc.shape) == DIAGRAMS[
                fmt
            ] and source.body == "France · " + PROOF
        if fmt in IMAGE_TYPES:
            return (
                source.page == 1
                and loc.confidence is not None
                and loc.top < 0.5
                and source.body == "Incident P1 : 15 minutes"
            )
        return (
            fmt == "pdf"
            and source.page == 2
            and loc.top < 0.12
            and source.body == "Incident P1 : 15 minutes."
        )

    def cell(self, loc: Cell) -> bool:
        fmt = self.extension
        if fmt in ("xlsx", "xlsb", "numbers"):
            return (loc.sheet, loc.address, loc.value) == (
                "Tarifs 2026",
                "D12",
                "149 €" if fmt == "numbers" else "149 € HT",
            ) and (fmt != "numbers" or loc.table == "France")
        if fmt == "xls":
            return (loc.sheet, loc.address, loc.value) == ("Atlas", "B2", "15 %")
        if fmt == "ods":
            return (loc.sheet, loc.address, loc.value) == ("Atlas", "AA5", "Atlas")
        if fmt in ("csv", "tsv"):
            return (loc.address, loc.label, loc.value) == (
                "B2",
                "Incident P1",
                "15 minutes",
            )
        if self.family == "slides":
            number = 2 if fmt == "key" else 3
            return (loc.slide, loc.block, loc.address, loc.value) == (
                number,
                number,
                "B2",
                "149 € HT",
            )
        return False

    def section(self, loc: Section, body: str) -> bool:
        fmt = self.extension
        if fmt in WORD_FORMATS or fmt in MARKUP:
            return loc.block == 6 and loc.path == PATH and body == PROOF
        if fmt == "xml" or fmt in TOPICS:
            return (
                loc.element == (XML_ELEMENT if fmt == "xml" else TOPICS[fmt])
                and body == "France · " + PROOF
            )
        if not loc.lines:
            return False
        lines = [loc.lines.start, loc.lines.end]
        if fmt in MAIL:
            mail = loc.mail
            return bool(
                mail
                and mail.message == (2 if fmt == "mbox" else 1)
                and mail.attachment
                and mail.attachment.number == 2
                and mail.attachment.name == "Délais.txt"
                and lines == [1, 1]
                and body == "France · " + PROOF
            )
        if fmt in CODE_LINES:
            return (
                loc.program == fmt
                and lines == CODE_LINES[fmt]
                and "France · " + PROOF + " INC-0427" in body
            )
        if fmt in DATA_LINES:
            return bool(
                loc.data
                and loc.data.pointer == POINTER
                and lines == [DATA_LINES[fmt]] * 2
                and body == VALUE
            )
        return (
            fmt == "log"
            and lines == [5, 7]
            and "INC-0427 France" in body
            and PROOF in body
        )


def cases() -> Iterator[Case]:
    yield Case("pdf", "pdf", pdf(), DELAY)
    for fmt in WORD_FORMATS:
        yield Case("word", fmt, document(fmt))
    yield Case("sheets", "xlsx", price_book.workbook(), PRICE)
    yield Case("sheets", "xlsb", xlsb.workbook(), PRICE)
    yield Case("sheets", "numbers", (DATA / "atlas.numbers").read_bytes(), FRANCE)
    yield Case(
        "sheets",
        "xls",
        excel.binary(),
        ("Quel taux pour l’incident P1 ?", "Incident P1 rate?"),
    )
    yield Case(
        "sheets", "ods", office.odf("ods"), ("Où figure Atlas ?", "Where is Atlas?")
    )
    for fmt, sep in (("csv", ","), ("tsv", "\t")):
        yield Case(
            "sheets",
            fmt,
            f"Service{sep}Delay\nIncident P1{sep}15 minutes".encode(),
            DELAY,
        )
    for fmt in ("pptx", "ppt", "odp", "key"):
        yield Case("slides", fmt, deck(fmt), FRANCE)
    for fmt, codec in IMAGE_TYPES.items():
        yield Case(
            "images", fmt, encode(page("Incident P1 : 15 minutes"), codec), DELAY
        )
    for fmt in DIAGRAMS:
        yield Case("diagrams", fmt, document(fmt))
    for fmt in MARKUP:
        yield Case("text", fmt, document(fmt))
    for fmt in (*DATA_LINES, "xml", *TOPICS, "log"):
        yield Case("data", fmt, document(fmt))
    for fmt in CODE_LINES:
        yield Case("code", fmt, document(fmt))
    for fmt in MAIL:
        yield Case("mail", fmt, document(fmt))


def matrix() -> list[Case]:
    samples = list(cases())
    assert sorted(s.extension for s in samples) == sorted(get_args(FileType))
    return samples
