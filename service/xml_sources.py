"""Cite mixed XML text with its own heading scope and expanded element path."""

from collections.abc import Iterator
from dataclasses import dataclass

from service.blocks import Chunk, Lines, Section
from service.segments import MAX_PASSAGES, Block, clean, split
from service.xml_tree import Element, read

TITLES = {"title", "navtitle"}
INLINE = {
    "b",
    "em",
    "i",
    "strong",
    "span",
    "ph",
    "u",
    "sup",
    "sub",
    "kbd",
    "small",
    "mark",
    "a",
    "tt",
}
CODE = {"pre", "code", "screen", "codeblock"}


@dataclass(frozen=True)
class Scope:
    path: tuple[str, ...] = ()
    heading: int = 0


def inline(node: Element) -> str:
    pieces = []
    for child in node.parts:
        if isinstance(child, str):
            pieces.append(child)
        elif child.tag.lower() in INLINE:
            pieces.append(inline(child))
        else:
            raise ValueError("invalid_file")
    return "".join(pieces)


class Blocks:
    def __init__(self) -> None:
        self.number = 0

    def emit(
        self,
        node: Element,
        text: str,
        address: list[str],
        scope: Scope,
        *,
        title: bool = False,
    ) -> Iterator[Chunk]:
        if not text.strip():
            return
        self.number += 1
        if self.number > MAX_PASSAGES or sum(map(len, address)) > 1024:
            raise ValueError("parser_limit")
        code = node.tag.lower() in CODE
        anchor = Section(
            block=self.number,
            role="heading" if title else "code" if code else "paragraph",
            level=len(scope.path) if title else None,
            path=list(scope.path),
            heading=scope.heading,
            lines=Lines(start=node.start, end=node.end),
            element=address,
        )
        labels = list(scope.path)
        if not title:
            labels.append(node.tag)
        section = " › ".join(labels)
        for part in split(Block(text, section[-160:])):
            yield part.model_copy(update={"location": anchor})

    def visit(self, node: Element, prefix: list[str], scope: Scope) -> Iterator[Chunk]:
        address = [*prefix, node.address]
        current = scope
        run: list[str] = []
        mixed = node.tag.lower() in INLINE | {"p", "para"} or any(
            isinstance(v, str) and v.strip() for v in node.parts
        )

        # Preserve text order across inline markup. Headings are inherited
        # only by subsequent siblings and their own descendants.
        def flush() -> Iterator[Chunk]:
            text = "".join(run)
            run.clear()
            if not node.preserve and node.tag.lower() not in CODE:
                text = " ".join(text.split())
            yield from self.emit(node, text, address, current)

        for part in node.parts:
            if isinstance(part, str):
                run.append(part)
            elif part.tag.lower() in INLINE and mixed:
                run.append(inline(part))
            else:
                yield from flush()
                if part.tag.lower() in TITLES:
                    title = " ".join(clean(inline(part)).split())
                    if title:
                        if len(scope.path) >= 10 or len(title) > 160:
                            raise ValueError("parser_limit")
                        current = Scope((*scope.path, title), self.number + 1)
                        yield from self.emit(
                            part, title, [*address, part.address], current, title=True
                        )
                else:
                    yield from self.visit(part, address, current)
        yield from flush()


def chunks(raw: str) -> Iterator[Chunk]:
    yield from Blocks().visit(read(raw), [], Scope())
