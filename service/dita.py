"""Preserve local DITA steps, navigation labels and block identity without copying targets."""

from collections.abc import Iterator
from dataclasses import dataclass, replace

from service.blocks import Chunk, DitaAnchor, Lines, Section
from service.dita_tree import NAVIGATION, TOPICS, children, omitted, read_tree
from service.segments import MAX_PASSAGES, Block, clean, split
from service.xml_sources import INLINE, Scope
from service.xml_tree import Element

PHRASES = INLINE | {
    "xref",
    "link",
    "codeph",
    "keyword",
    "term",
    "uicontrol",
    "menucascade",
    "filepath",
    "varname",
    "userinput",
    "wintitle",
    "cite",
    "q",
    "tm",
    "apiname",
    "option",
    "msgph",
    "sub",
    "sup",
    "systemoutput",
    "text",
}
CODE = {"pre", "codeblock", "screen", "lines"}
TITLES = {"title", "mainbooktitle", "navtitle"}


def phrase(node: Element) -> str:
    parts = []
    for part in node.parts:
        if isinstance(part, str):
            parts.append(part)
        elif not omitted(part):
            if part.tag not in PHRASES:
                raise ValueError("invalid_file")
            parts.append(phrase(part))
    return "".join(parts)


def navigation(node: Element) -> tuple[str, Element]:
    # Only the navigation label is published from topic metadata.
    labels = [
        child
        for meta in children(node)
        if meta.tag == "topicmeta"
        for child in children(meta)
        if child.tag == "navtitle"
    ]
    if len(labels) > 1:
        raise ValueError("invalid_file")
    if labels:
        return phrase(labels[0]), labels[0]
    return node.props.get("navtitle", ""), node


@dataclass(frozen=True)
class Context:
    scope: Scope
    anchor: DitaAnchor
    path: tuple[str, ...] = ()

    def enter(self, node: Element) -> "Context":
        label = node.props.get("id")
        anchor = self.anchor
        if node.tag in TOPICS:
            anchor = DitaAnchor(map=False, topic=label)
        elif label or node.tag == "step":
            step = anchor.step
            if node.tag == "step":
                step = int(node.address.rsplit("[", 1)[1][:-1])
            anchor = DitaAnchor(
                map=anchor.map, topic=anchor.topic, id=label or anchor.id, step=step
            )
        return Context(self.scope, anchor, (*self.path, node.address))


class Reader:
    def __init__(self) -> None:
        self.block = 0

    def heading(self, ctx: Context, title: str) -> Context:
        text = " ".join(clean(title).split())
        if len(ctx.scope.path) >= 10 or len(text) > 160:
            raise ValueError("parser_limit")
        if not text:
            return ctx
        return replace(ctx, scope=Scope((*ctx.scope.path, text), self.block + 1))

    def emit(
        self, ctx: Context, node: Element, body: str, *, heading: bool = False
    ) -> Iterator[Chunk]:
        code = node.tag in CODE
        text = body if code or node.preserve else " ".join(body.split())
        if not text.strip():
            return
        self.block += 1
        if self.block > MAX_PASSAGES or sum(map(len, ctx.path)) > 1024:
            raise ValueError("parser_limit")
        anchor = Section(
            block=self.block,
            role="heading" if heading else "code" if code else "paragraph",
            level=len(ctx.scope.path) if heading else None,
            path=list(ctx.scope.path),
            heading=ctx.scope.heading,
            element=list(ctx.path),
            dita=ctx.anchor,
            lines=Lines(start=node.start, end=node.end),
        )
        section = " › ".join(ctx.scope.path)
        for part in split(Block(text, section[-160:] or None)):
            yield part.model_copy(update={"location": anchor})

    def visit(self, node: Element, parent: Context) -> Iterator[Chunk]:
        if omitted(node):
            return
        ctx = parent.enter(node)
        if node.tag in NAVIGATION:
            title, source = navigation(node)
            if title.strip():
                branch = any(child.tag in NAVIGATION for child in children(node))
                if branch:
                    ctx = self.heading(ctx, title)
                yield from self.emit(ctx, source, title, heading=branch)
        current = ctx
        run: list[str] = []

        def flush() -> Iterator[Chunk]:
            text = "".join(run)
            run.clear()
            yield from self.emit(current, node, text)

        for part in node.parts:
            if isinstance(part, str):
                run.append(part)
            elif omitted(part) or part.tag in ("topicmeta", "titlealts"):
                continue
            elif part.tag in PHRASES:
                run.append(phrase(part))
            else:
                yield from flush()
                if part.tag in TITLES:
                    title = phrase(part)
                    if title.strip():
                        current = self.heading(ctx, title)
                        yield from self.emit(
                            current.enter(part), part, title, heading=True
                        )
                elif part.tag == "booktitle":
                    main = next(
                        (x for x in children(part) if x.tag == "mainbooktitle"), None
                    )
                    if main:
                        title = phrase(main)
                        current = self.heading(ctx, title)
                        yield from self.emit(
                            current.enter(part).enter(main), main, title, heading=True
                        )
                else:
                    yield from self.visit(part, current)
        yield from flush()


def topic(text: str, fmt: str) -> Iterator[Chunk]:
    yield from Reader().visit(
        read_tree(text, fmt), Context(Scope(), DitaAnchor(map=fmt == "ditamap"))
    )
