"""Read bounded editor forms without writing client filenames to disk."""

import logging
import re

from pydantic import BaseModel
from python_multipart import MultipartParser
from python_multipart.multipart import parse_options_header

from service.errors import Problem

_form_log = logging.getLogger(__name__ + ".syntax")
_form_log.propagate = False
_form_log.addHandler(logging.NullHandler())


def contract(model: type[BaseModel]) -> dict[str, object]:
    return {
        "requestBody": {
            "content": {
                "multipart/form-data": {
                    "schema": model.model_json_schema(),
                    "encoding": {
                        "content": {"contentType": "application/octet-stream"}
                    },
                }
            }
        }
    }


class Parts:
    """One binary file and scalar UTF-8 fields. No implicit list or last value wins."""

    def __init__(self, maximum: int) -> None:
        self.maximum = maximum
        self.result: dict[str, bytes | str | int] = {}
        self.headers: dict[bytes, bytes] = {}
        self.name = ""
        self.key = bytearray()
        self.value = bytearray()
        self.content = bytearray()
        self.complete = False

    def header_field(self, data: bytes, start: int, end: int) -> None:
        self.key.extend(data[start:end])

    def header_value(self, data: bytes, start: int, end: int) -> None:
        self.value.extend(data[start:end])

    def header_end(self) -> None:
        key = bytes(self.key).lower()
        if key in self.headers or key not in (b"content-disposition", b"content-type"):
            raise Problem("invalid", 422)
        self.headers[key] = bytes(self.value)
        self.key.clear()
        self.value.clear()

    def headers_finished(self) -> None:
        value = self.headers.get(b"content-disposition", b"")
        disposition, params = parse_options_header(value)
        self.name = params.get(b"name", b"").decode("ascii")
        if (
            disposition != b"form-data"
            or not self.name
            or self.name in self.result
            or len(self.result) >= 7
            or (self.name == "content") != (b"filename" in params)
        ):
            raise Problem("invalid", 422)
        self.headers.clear()

    def data(self, data: bytes, start: int, end: int) -> None:
        size = len(self.content) + end - start
        if self.name == "content":
            if size > self.maximum:
                raise Problem("too_large", 413)
        elif size > 1024:
            raise Problem("invalid", 422)
        self.content.extend(memoryview(data)[start:end])

    def part_end(self) -> None:
        if self.name == "content":
            self.result[self.name] = bytes(self.content)
        else:
            field = self.content.decode("utf-8")
            if self.name == "revision":
                if not re.fullmatch(r"[1-9][0-9]{0,9}", field):
                    raise Problem("invalid", 422)
                self.result[self.name] = int(field)
            else:
                self.result[self.name] = field
        self.content.clear()

    def end(self) -> None:
        self.complete = True


def read[T: BaseModel](model: type[T], media: str, raw: bytes, maximum: int) -> T:
    # The HTTP boundary enforces the overall length and read deadline. Never
    # hand a submitted path or a temporary upload to the document parser.
    parts = Parts(maximum)
    try:
        kind, params = parse_options_header(media)
        boundary = params.get(b"boundary", b"")
        if kind != b"multipart/form-data" or not 1 <= len(boundary) <= 70:
            raise Problem("invalid", 422)
        parser = MultipartParser(
            boundary,
            {
                "on_header_field": parts.header_field,
                "on_header_value": parts.header_value,
                "on_header_end": parts.header_end,
                "on_headers_finished": parts.headers_finished,
                "on_part_data": parts.data,
                "on_part_end": parts.part_end,
                "on_end": parts.end,
            },
            max_header_count=2,
            max_header_size=1024,
        )
        # Syntax warnings may contain bytes from the request. The HTTP layer
        # logs the structured rejection and its correlation ID instead.
        parser.logger = _form_log
        parser.write(raw)
        parser.finalize()
        if not parts.complete:
            raise Problem("invalid", 422)
        return model.model_validate(parts.result)
    except ValueError:
        raise Problem("invalid", 422) from None
