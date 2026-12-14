"""Generate and compact a single synthetic binary deck with a private profile."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from make_slides import source

if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if sys.argv[2:] == ["capture"]:
            from tests.slide_capture import odp

            input_file = folder / "atlas.odp"
            input_file.write_bytes(odp())
        else:
            input_file = folder / "atlas.fodp"
            input_file.write_text(source(), encoding="utf-8")
        subprocess.run(
            [
                "soffice",
                "-env:UserInstallation=" + (folder / "profile").as_uri(),
                "--headless",
                "--convert-to",
                "ppt:MS PowerPoint 97",
                "--outdir",
                tmp,
                str(input_file),
            ],
            check=True,
            timeout=60,
        )
        subprocess.run(
            [
                "node",
                "scripts/make-ppt.cjs",
                sys.argv[1],
                str(folder / "atlas.ppt"),
                *sys.argv[2:],
            ],
            check=True,
            timeout=20,
        )
