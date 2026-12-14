"""Create two passive RTF examples with no client data."""

import re
import subprocess
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from docs.validation.fixtures.make_word import source
from tests.slide_capture import screenshot


def capture() -> bytes:
    stream = BytesIO()
    screenshot().save(stream, format="PNG", dpi=(254, 254))
    return (
        rb"{\rtf1\ansi\ansicpg1252\uc1"
        rb"{\fonttbl{\f0\froman Times New Roman;}}"
        rb"{\stylesheet{\s0 Normal;}{\s1\outlinelevel0\b Heading 1;}}"
        rb"\pard\plain\s1\outlinelevel0\b Support Atlas\par "
        rb"\pard\plain Escalade\par "
        rb"\pard\plain {\pict\pngblip\picw1400\pich640\picwgoal8000\pichgoal3600"
        rb"\piccropt1800\piccropr3200 "
        + stream.getvalue().hex().encode()
        + rb"}\par {\*\private SECRET 888}\pard Contacter la permanence.\par}"
    )


def support(directory: Path) -> bytes:
    (directory / "support.fodt").write_text(source(), encoding="utf-8")
    subprocess.run(
        [
            "soffice",
            "-env:UserInstallation=" + (directory / "profile").as_uri(),
            "--headless",
            "--convert-to",
            "rtf",
            "--outdir",
            str(directory),
            str(directory / "support.fodt"),
        ],
        check=True,
        timeout=60,
    )
    data = (directory / "support.rtf").read_bytes()
    # Omit optional build and author data. Preserve styles, notes and tables.
    start = data.index(rb"{\*\generator ")
    end = data.index(rb"\deftab", start)
    result = data[:start] + data[end:]
    if re.search(rb"(?i)(\\author|\\operator|\\info\b|/Users/)", result):
        raise ValueError("Unexpected metadata")
    return result


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        target = Path("tests/data")
        (target / "support.rtf").write_bytes(support(Path(tmp)))
        (target / "capture.rtf").write_bytes(capture())
