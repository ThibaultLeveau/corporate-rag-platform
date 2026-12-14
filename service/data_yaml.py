"""Read YAML events only. No constructor, tag resolution or alias expansion."""

from collections.abc import Iterator
from dataclasses import dataclass

import yaml
from yaml.events import (
    AliasEvent,
    CollectionStartEvent,
    DocumentEndEvent,
    DocumentStartEvent,
    Event,
    MappingEndEvent,
    MappingStartEvent,
    NodeEvent,
    ScalarEvent,
    SequenceEndEvent,
    SequenceStartEvent,
    StreamEndEvent,
    StreamStartEvent,
)

from service.data_sources import Address, Value, depth, key, quoted
from service.segments import MAX_PASSAGES


@dataclass
class Stream:
    events: list[Event]
    position: int = 0

    def current(self) -> Event:
        if self.position >= len(self.events):
            raise ValueError("invalid_file")
        return self.events[self.position]

    def advance(self, expected: type[Event]) -> None:
        if isinstance(self.current(), expected):
            self.position += 1
            return
        raise ValueError("invalid_file")

    def read(
        self, path: Address, record: int | None, first: int | None = None
    ) -> Iterator[Value]:
        depth(path)
        event = self.current()
        if isinstance(event, MappingStartEvent):
            self.position += 1
            seen: set[str] = set()
            while not isinstance(self.current(), MappingEndEvent):
                field = self.current()
                if not isinstance(field, ScalarEvent) or not field.start_mark:
                    raise ValueError("invalid_file")
                name = key(field.value)
                if name in seen or name == "<<":
                    raise ValueError("invalid_file")
                seen.add(name)
                self.position += 1
                yield from self.read((*path, name), record, field.start_mark.line + 1)
            self.position += 1
        elif isinstance(event, SequenceStartEvent):
            self.position += 1
            i = 0
            while not isinstance(self.current(), SequenceEndEvent):
                yield from self.read((*path, i), record)
                i += 1
            self.position += 1
        elif (
            isinstance(event, ScalarEvent)
            and path
            and event.start_mark
            and event.end_mark
        ):
            self.position += 1
            start = first or event.start_mark.line + 1
            # A literal block often ends at column zero of the next line.
            end = event.end_mark.line + int(event.end_mark.column != 0)
            value = quoted(event.value) if event.value or event.style else "null"
            yield Value(path, value, start, max(start, end), record)
        else:
            raise ValueError("invalid_file")


def values(text: str) -> Iterator[Value]:
    if any(c in text for c in ("\x85", "\u2028", "\u2029", "\ufeff")) or any(
        line.startswith("%") for line in text.split("\n")
    ):
        raise ValueError("invalid_file")
    events: list[Event] = []
    docs = 0
    try:
        for event in yaml.parse(text, Loader=yaml.BaseLoader):
            if isinstance(event, DocumentStartEvent):
                docs += 1
                if event.version or event.tags:
                    raise ValueError("invalid_file")
            if (
                isinstance(event, AliasEvent)
                or (isinstance(event, NodeEvent) and event.anchor)
                or (
                    isinstance(event, (CollectionStartEvent, ScalarEvent)) and event.tag
                )
            ):
                raise ValueError("invalid_file")
            if docs > MAX_PASSAGES or len(events) >= 16000:
                raise ValueError("parser_limit")
            events.append(event)
    except yaml.YAMLError:
        raise ValueError("invalid_file") from None
    stream = Stream(events)
    stream.advance(StreamStartEvent)
    for i in range(1, docs + 1):
        stream.advance(DocumentStartEvent)
        yield from stream.read((), i if docs > 1 else None)
        stream.advance(DocumentEndEvent)
    stream.advance(StreamEndEvent)
