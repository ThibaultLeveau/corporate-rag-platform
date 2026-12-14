"""Build Word 97 fixtures from synthetic flat ODT and RTF sources."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from docs.validation.fixtures.make_word_pictures import illustrated, source

if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        for stem, body in [
            ("support", source()),
            ("capture", illustrated()),
            ("inline", None),
        ]:
            if body is None:
                file = base / "inline.rtf"
                file.write_bytes(Path("tests/data/capture.rtf").read_bytes())
            else:
                file = base / (stem + ".fodt")
                file.write_text(body, encoding="utf-8")
            subprocess.run(
                [
                    "soffice",
                    "-env:UserInstallation=" + (base / "profile").as_uri(),
                    "--headless",
                    "--convert-to",
                    "doc:MS Word 97",
                    "--outdir",
                    str(base),
                    str(file),
                ],
                check=True,
                timeout=60,
            )
            subprocess.run(
                [
                    "node",
                    "scripts/make-doc.cjs",
                    sys.argv[1],
                    str(file.with_suffix(".doc")),
                    stem,
                ],
                check=True,
                timeout=30,
            )
