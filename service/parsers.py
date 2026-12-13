"""Run one typed extraction in the restricted parser process."""

import json
import subprocess
import sys
from pathlib import Path

from pydantic import TypeAdapter

from service import originals
from service.blocks import IMAGE_TYPES, CaptureSettings
from service.errors import Problem


def run[T](
    fmt: str,
    raw: originals.Original,
    policy: CaptureSettings,
    result_type: TypeAdapter[T],
    *options: str,
) -> T:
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
                timeout=55 if fmt == "pdf" or fmt in IMAGE_TYPES else 12,
                check=True,
            )
        result = json.loads(proc.stdout)
        if isinstance(result, str):
            raise Problem(result, 422)
        return result_type.validate_python(result, strict=True)
    except (subprocess.SubprocessError, ValueError):
        raise Problem("parser_limit", 422) from None
