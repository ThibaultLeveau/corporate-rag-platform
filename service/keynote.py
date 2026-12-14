"""Follow the active Keynote slide tree, never the package's string pool."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import partial
from math import hypot, isfinite
from struct import unpack
from zipfile import ZipFile

from service import numbers, slides
from service.iwork import Archive, Message
from service.iwork_images import Media
from service.sheet_issues import SheetIssues
from service.slide_images import FULL, Bounds, Layout, Shape, intersection


def scalar(data: Message, key: int) -> float:
    raw = data.number(key)
    if raw > 0xFFFFFFFF:
        raise ValueError("invalid_file")
    value: float = unpack("<f", raw.to_bytes(4, "little"))[0]
    if not isfinite(value):
        raise ValueError("invalid_file")
    return value


def size(data: Message) -> tuple[float, float]:
    return scalar(data, 1), scalar(data, 2)


def visible(drawable: Message, parent: int, bounds: tuple[float, float] | None) -> bool:
    if drawable.reference(2) != parent:
        raise ValueError("invalid_file")
    geometry = drawable.child(1)
    w, h = size(geometry.child(2))
    if w <= 0 or h <= 0:
        return False
    if bounds is None:
        return True
    x, y = size(geometry.child(1))
    # A group's children are in its local coordinate system. Apply the
    # canvas test only to top-level drawables. Include rotated footprints.
    if geometry.number(4, 0):
        x, y = x + w / 2, y + h / 2
        w = h = hypot(w, h)
        x, y = x - w / 2, y - h / 2
    return x < bounds[0] and y < bounds[1] and x + w > 0 and y + h > 0


def position(drawable: Message, canvas: tuple[float, float]) -> Bounds | None:
    geometry = drawable.child(1)
    if geometry.number(4, 0) or geometry.number(3, 0) & ~3:
        return None
    w, h = size(geometry.child(2))
    x, y = size(geometry.child(1))
    return x / canvas[0], y / canvas[1], (x + w) / canvas[0], (y + h) / canvas[1]


def opaque(archive: Archive, shape: Message) -> bool:
    if 2 not in shape.fields:
        return True
    key = shape.reference(2)
    for _ in range(32):
        kind = archive.objects[key].kind
        if kind not in (2025, 3015):
            raise ValueError("invalid_file")
        style = archive.read(key, kind)
        if kind == 2025:
            style = style.child(1)
        if 11 in style.fields:
            props = style.child(11)
            if 3 in props.fields:
                return scalar(props, 3) > 0
        base = style.child(1)
        if 3 not in base.fields:
            return True
        key = base.reference(3)
    raise ValueError("parser_limit")


def text(storage: Message) -> str:
    if not storage.number(10, 1):
        return ""
    if 21 in storage.fields or 22 in storage.fields:
        raise ValueError("invalid_file")
    parts = []
    for value in storage.fields.get(3, []):
        if not isinstance(value, bytes):
            raise TypeError("invalid_file")
        parts.append(value.decode("utf-8"))
    return "".join(parts).replace("\ufffc", " ")


def order(slide: Message) -> list[int]:
    owned = [ref.number(1) for ref in slide.children(7)]
    if 42 not in slide.fields:
        return owned
    explicit = [ref.number(1) for ref in slide.children(42)]
    if sorted(owned) != sorted(explicit):
        raise ValueError("invalid_file")
    return explicit


@dataclass
class Deck:
    archive: Archive
    canvas: tuple[float, float]
    issues: SheetIssues = field(default_factory=SheetIssues)
    visited: set[int] = field(default_factory=set)
    notes: set[int] = field(default_factory=set)
    number: int = 0
    media: Media | None = None
    component: int = 0

    def claim(self, ident: int) -> int:
        if ident in self.visited or ident in self.notes:
            raise ValueError("invalid_file")
        self.visited.add(ident)
        return self.archive.objects[ident].kind

    def same_component(self, key: int, owner: int) -> None:
        # The text layer belongs to its slide component. Never follow a
        # storage link into a master, a skipped slide or a different edit.
        if self.archive.objects[key].component != self.archive.objects[owner].component:
            raise ValueError("invalid_file")

    def shapes(
        self,
        parent: int,
        keys: list[int],
        depth: int = 0,
    ) -> Iterator[Shape]:
        if depth > 32:
            raise ValueError("parser_limit")
        screen = self.canvas if depth == 0 else None
        for key in keys:
            kind = self.claim(key)
            if kind not in (7, 2011, 3005, 3008, 6000):
                # An unknown foreground object may cover another picture.
                yield Shape(None, None)
                continue
            obj = self.archive.read(key, kind)
            if kind != 6000:
                self.same_component(key, parent)
            info = obj.child(1) if kind == 7 else obj
            drawable = info.child(1).child(1) if kind in (7, 2011) else obj.child(1)
            if not visible(drawable, parent, screen):
                continue
            box = position(drawable, self.canvas) if not depth else None
            if box and not intersection(FULL, box):
                continue
            if kind == 3008:
                # A nested group's geometry is local to the group. Keep its
                # text, but never project group images as if they were global.
                children = [r.number(1) for r in obj.children(2)]
                for child in self.shapes(key, children, depth + 1):
                    yield Shape(box, child.content)
                yield Shape(box, None)
            elif kind == 3005:
                if not self.media or box is None:
                    raise ValueError("invalid_file")
                yield Shape(box, self.media.picture(self.component, key, obj))
            elif kind == 6000:
                if obj.number(16, 0) or 15 in obj.fields:
                    raise ValueError("invalid_file")
                model_id = obj.reference(2)
                self.claim(model_id)
                model = self.archive.read(model_id, 6001)
                table = numbers.Table(self.archive, model, str(self.number), None)
                yield Shape(
                    box, slides.Table(partial(table.rows, self.issues, self.number))
                )
            elif opaque(self.archive, info.child(1)):
                if 4 not in info.fields and 2 not in info.fields:
                    yield Shape(box, None)
                    continue
                storage = info.reference(4 if 4 in info.fields else 2)
                if 2 in info.fields and info.reference(2) != storage:
                    raise ValueError("invalid_file")
                self.same_component(storage, key)
                self.claim(storage)
                yield Shape(box, text(self.archive.read(storage, 2001)))

    def pages(self, node_id: int, depth: int = 0) -> Iterator[tuple[int, int, Message]]:
        if depth > 32 or self.number >= 300:
            raise ValueError("parser_limit")
        self.claim(node_id)
        node = self.archive.read(node_id, 4)
        self.number += 1
        ident = node.reference(2)
        self.claim(ident)
        slide = self.archive.read(ident, 5)
        if 27 in slide.fields:
            note = self.archive.read(slide.reference(27), 15)
            if 1 in note.fields:
                self.notes.add(note.reference(1))
        if not node.number(4, 0) and slide.number(19, 1):
            # Master slides have no template of their own.
            if 17 not in slide.fields:
                raise ValueError("invalid_file")
            yield self.number, ident, slide
        for child in node.children(1):
            yield from self.pages(child.number(1), depth + 1)

    def index(self, tree: Message) -> dict[int, tuple[int, Message]]:
        roots = [ref.number(1) for ref in tree.children(2)]
        if not roots and 1 in tree.fields:
            roots = [
                r.number(1) for r in self.archive.read(tree.reference(1), 4).children(1)
            ]
        if not roots:
            raise ValueError("invalid_file")
        # Reserve all note storages before following any shape reference.
        return {
            n: (ident, slide) for root in roots for n, ident, slide in self.pages(root)
        }


class Presentation:
    def __init__(self, package: ZipFile) -> None:
        archive = Archive.load(package)
        show = archive.read(archive.read(1, 1).reference(2), 2)
        bounds = size(show.child(4))
        if min(bounds) <= 0:
            raise ValueError("invalid_file")
        self.base = Deck(archive, bounds, media=Media(package, archive))
        self.pages = self.base.index(show.child(3))
        w, h = bounds
        scale = 2600 / max(w, h)
        self.size = (max(1, round(w * scale)), max(1, round(h * scale)))

    def layout(self, number: int) -> Layout:
        total = self.base.number
        if not 1 <= number <= total:
            raise ValueError("invalid_file")
        if number not in self.pages:
            return Layout(number, total, self.size, [])
        ident, slide = self.pages[number]
        deck = Deck(
            self.base.archive,
            self.base.canvas,
            number=number,
            component=ident,
            media=self.base.media,
            notes=self.base.notes,
            visited=self.base.visited.copy(),
        )
        shown: list[Shape] = []
        for item in deck.shapes(ident, order(slide)):
            if len(shown) >= 1200:
                raise ValueError("parser_limit")
            shown.append(item)
        return Layout(number, total, self.size, shown, deck.issues)
