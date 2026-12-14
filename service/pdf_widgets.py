"""Cross-check page widgets with their owners before looking at an appearance."""

from dataclasses import dataclass
from math import isfinite
from typing import Literal

from pypdf import PdfReader
from pypdf.generic import (
    ArrayObject,
    BooleanObject,
    DictionaryObject,
    IndirectObject,
    NameObject,
    StreamObject,
    TextStringObject,
)

from service.scans import Box
from service.segments import clean

MAX_WIDGETS = 100
MAX_FIELDS = 4096
MAX_ANNOTATIONS = 1024
MAX_DEPTH = 32


@dataclass(frozen=True)
class Expected:
    kind: Literal["text", "choice", "checkbox", "radio"]
    value: str
    normal: StreamObject
    checked: bool | None = None


@dataclass(frozen=True)
class Widget:
    area: Box
    expected: Expected | None


def resolve(value: object) -> object:
    return value.get_object() if isinstance(value, IndirectObject) else value


def sequence(value: object, maximum: int) -> list[object]:
    items = resolve(value)
    if items is None:
        return []
    if not isinstance(items, ArrayObject):
        raise TypeError("invalid_file")
    if len(items) > maximum:
        raise ValueError("parser_limit")
    return list(items)


def integer(value: object) -> int:
    result = resolve(value)
    if not isinstance(result, int) or result < 0:
        raise ValueError("invalid_file")
    return result


def display(value: object) -> str:
    if isinstance(value, TextStringObject) and len(value) <= 360:
        return " ".join(clean(value).split())
    return ""


def choice(options: object, value: str) -> str:
    matches = []
    for item in sequence(options, MAX_FIELDS):
        entry = resolve(item)
        if isinstance(entry, ArrayObject):
            if len(entry) != 2:
                return ""
            key, label = entry
        else:
            key = label = entry
        if display(resolve(key)) == value:
            matches.append(display(resolve(label)))
    return matches[0] if len(matches) == 1 else ""


def saved(widget: DictionaryObject, inherited: dict[str, object]) -> Expected | None:
    flags = integer(inherited.get("/Ff", 0))
    kind = inherited.get("/FT")
    value = inherited.get("/V")
    ap = resolve(widget.get("/AP"))
    if not isinstance(ap, DictionaryObject):
        return None
    normal = resolve(ap.get("/N"))
    if kind == "/Btn":
        # Push buttons and action labels are not saved answers.
        state = widget.get("/AS")
        if (
            flags & (1 << 16)
            or not isinstance(normal, DictionaryObject)
            or not isinstance(value, NameObject)
            or not isinstance(state, NameObject)
            or "/Off" not in normal
            or state not in normal
        ):
            return None
        radio = bool(flags & (1 << 15))
        checked = state != "/Off"
        if state != value and (checked or not radio or value in normal):
            return None
        appearance = resolve(normal.get(state))
        if not isinstance(appearance, StreamObject):
            return None
        return Expected(
            "radio" if radio else "checkbox",
            "☑" if checked else "☐",
            appearance,
            checked,
        )
    if not isinstance(normal, StreamObject):
        return None
    shown = display(value)
    if not shown:
        return None
    if kind == "/Tx" and not flags & ((1 << 13) | (1 << 20) | (1 << 25)):
        return Expected("text", shown, normal)
    if kind == "/Ch" and not flags & (1 << 21):
        option = choice(inherited.get("/Opt"), shown)
        if option:
            return Expected("choice", option, normal)
    return None


def matches(entries: list[object], ref: IndirectObject) -> bool:
    return (
        sum(isinstance(entry, IndirectObject) and entry == ref for entry in entries)
        == 1
    )


def owner(
    form: object, ref: IndirectObject, widget: DictionaryObject
) -> Expected | None:
    if not isinstance(form, DictionaryObject) or "/XFA" in form:
        return None
    fresh = resolve(form.get("/NeedAppearances"))
    if fresh is not None and (not isinstance(fresh, BooleanObject) or fresh.value):
        return None
    # Walk back to a named terminal field or its ancestors. Require every
    # reverse edge. A page annotation alone is not a trusted field.
    inherited: dict[str, object] = {}
    seen: set[int] = set()
    named = False
    current = widget
    for _ in range(MAX_DEPTH):
        if ref.idnum in seen or any(
            k in current for k in ("/A", "/AA", "/OC", "/RV", "/RichMediaContent")
        ):
            return None
        seen.add(ref.idnum)
        named |= bool(display(resolve(current.get("/T"))))
        for key in ("/FT", "/V", "/Ff", "/Opt"):
            if key in current:
                value = resolve(current.get(key))
                # Never downgrade a parent's password or file-selection flag.
                if key == "/Ff":
                    inherited[key] = integer(inherited.get(key, 0)) | integer(value)
                elif key in inherited:
                    return None
                else:
                    inherited[key] = value
        parent = current.get("/Parent")
        if parent is None:
            if named and matches(sequence(form.get("/Fields"), MAX_FIELDS), ref):
                return saved(widget, inherited)
            return None
        if not isinstance(parent, IndirectObject):
            return None
        node = resolve(parent)
        if not isinstance(node, DictionaryObject) or not matches(
            sequence(node.get("/Kids"), MAX_FIELDS), ref
        ):
            return None
        ref, current = parent, node
    raise ValueError("parser_limit")


def box(value: object) -> Box:
    values = sequence(value, 4)
    if len(values) != 4:
        raise ValueError("invalid_file")
    x, y, right, top = (float(str(resolve(v))) for v in values)
    if not all(map(isfinite, (x, y, right, top))) or x >= right or y >= top:
        raise ValueError("invalid_file")
    return x, y, right, top


def intersect(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def widgets(reader: PdfReader, number: int) -> list[Widget]:
    page = reader.pages[number - 1]
    annotations = sequence(page.get("/Annots"), MAX_ANNOTATIONS)
    if not annotations:
        return []
    if not any(
        isinstance(item := resolve(ref), DictionaryObject)
        and item.get("/Subtype") == "/Widget"
        for ref in annotations
    ):
        return []
    # The optional /P back-pointer alone cannot prove which page owns a
    # widget. Reusing an annotation on a second page makes both ambiguous.
    other_ids: set[int] = set()
    checked = 0
    for index, other in enumerate(reader.pages, 1):
        if index == number:
            continue
        links = sequence(other.get("/Annots"), MAX_ANNOTATIONS)
        checked += len(links)
        if checked > 16384:
            raise ValueError("parser_limit")
        other_ids.update(
            link.idnum for link in links if isinstance(link, IndirectObject)
        )
    form = resolve(reader.root_object.get("/AcroForm"))
    controls: list[Widget] = []
    occupied = []
    for ref in annotations:
        obj = resolve(ref)
        if not isinstance(obj, DictionaryObject):
            continue
        flags = integer(obj.get("/F", 0))
        if flags & (1 | 2 | 32):
            continue
        if obj.get("/Subtype") != "/Widget":
            bounds = sequence(obj.get("/Rect"), 4)
            if len(bounds) == 4 and bounds[0] != bounds[2] and bounds[1] != bounds[3]:
                occupied.append(box(obj.get("/Rect")))
            continue
        if len(controls) >= MAX_WIDGETS:
            raise ValueError("parser_limit")
        area = box(obj.get("/Rect"))
        expected = None
        if (
            isinstance(ref, IndirectObject)
            and ref.idnum not in other_ids
            and ("/P" not in obj or obj.get("/P") == page.indirect_reference)
            and not flags & (8 | 16 | 256)
        ):
            expected = owner(form, ref, obj)
        controls.append(Widget(area, expected))
        occupied.append(area)
    return [
        item
        if sum(intersect(item.area, other) for other in occupied) == 1
        else Widget(item.area, None)
        for item in controls
    ]
