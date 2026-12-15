"""Run one typed extraction in the restricted parser process."""

import json
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from pydantic import TypeAdapter

from service import originals
from service.blocks import MAIL_FORMATS, PAGED_FORMATS, WORD_IMAGES, CaptureSettings
from service.errors import Problem

_observer: ContextVar[Callable[[int], None] | None] = ContextVar(
    "parser_peak", default=None
)


@contextmanager
def observe_peak(receive: Callable[[int], None]) -> Iterator[None]:
    high = 0

    def update(size: int) -> None:
        nonlocal high
        if size > high:
            receive(size)
            high = size

    token = _observer.set(update)
    try:
        yield
    finally:
        _observer.reset(token)


def run[T](
    fmt: str,
    raw: originals.Original,
    policy: CaptureSettings,
    result_type: TypeAdapter[T],
    *options: str,
) -> T:
    # Preserve the bounded, offline 0056 preflight when OCR is disabled.
    timed_ocr = (
        fmt in PAGED_FORMATS and (fmt not in WORD_IMAGES or policy.enabled)
    ) or (fmt in MAIL_FORMATS and policy.enabled)
    observer = _observer.get()
    env = {"PYTHONDONTWRITEBYTECODE": "1"}
    if observer:
        env["REPORT_RSS"] = "1"
    try:
        with originals.input_stream(raw) as stream:
            proc = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(Path(__file__).with_name("extract.py")),
                    fmt,
                    policy.model_dump_json(),
                    *options,
                ],
                stdin=stream,
                input=raw if isinstance(raw, bytes) else None,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=env,
                timeout=55 if timed_ocr else 12,
                check=True,
            )
        output = proc.stdout
        if observer:
            # JSON cannot contain a literal ASCII record separator. Never
            # capture parser stderr or an inherited worker-wide high water mark.
            body, separator, metric = output.rpartition(b"\x1e")
            if separator:
                output = body
                if 0 < len(metric) <= 13 and metric.isdigit():
                    observer(int(metric))
        result = json.loads(output)
        if isinstance(result, str):
            raise Problem(result, 422)
        return result_type.validate_python(result, strict=True)
    except (subprocess.SubprocessError, ValueError):
        raise Problem("parser_limit", 422) from None
