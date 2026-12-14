"""Run one typed extraction in the restricted parser process."""

import json
import subprocess
import sys
from pathlib import Path

from pydantic import TypeAdapter

from service import originals
from service.blocks import MAIL_FORMATS, PAGED_FORMATS, WORD_IMAGES, CaptureSettings
from service.errors import Problem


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
                env={"PYTHONDONTWRITEBYTECODE": "1"},
                timeout=55 if timed_ocr else 12,
                check=True,
            )
        result = json.loads(proc.stdout)
        if isinstance(result, str):
            raise Problem(result, 422)
        return result_type.validate_python(result, strict=True)
    except (subprocess.SubprocessError, ValueError):
        raise Problem("parser_limit", 422) from None
