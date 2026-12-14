"""Generate synthetic 7-Zip fixtures in isolation. Only the comparison uses bench.7z."""

import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def build(
    dest: Path, name: str, sources: dict[str, bytes | None], *options: str
) -> None:
    program = shutil.which("7zz") or shutil.which("7z")
    if not program:
        raise SystemExit("Install 7-Zip 25.01.")
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        for filename, body in sources.items():
            path = root / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            if body is None:
                path.symlink_to("alpha.txt")
            else:
                path.write_bytes(body)
        output = dest / (name + ".7z")
        if output.exists():
            raise SystemExit("Use an empty output folder.")
        subprocess.run(
            [
                program,
                "a",
                "-t7z",
                "-mtm=off",
                "-mta=off",
                "-mtc=off",
                "-mmt=1",
                *options,
                str(output),
                ".",
            ],
            cwd=root,
            check=True,
            timeout=30,
            stdout=subprocess.DEVNULL,
        )
        print(name, output.stat().st_size)


def main(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    files = {
        "Équipe/Échéances.txt": b"INC-7621. P1 response delay: 17 minutes.",
        "Équipe/Note.pdf": b"Bad PDF",
        ".temporary": b"ignored",
        "Copies/Échéances.txt": b"Unrelated note.",
    }
    build(dest, "support", files, "-m0=lzma2", "-ms=on", "-md=1m")
    two = {"alpha.txt": b"First example.", "bravo.txt": b"Second example."}
    build(dest, "stored", two, "-m0=Copy", "-ms=off", "-mhc=off")
    build(dest, "link", {**two, "shortcut.txt": None}, "-snl")
    build(dest, "duplicate", {**two, "ALPHA.TXT": b"Duplicate"})
    build(dest, "ratio", {"plain.txt": b"x" * 500000})
    # This fixed synthetic password protects only public, fictitious text.
    for scope in ("on", "off"):
        build(dest, "protected-" + scope, two, "-pExampleFixture", "-mhe=" + scope)
    generator = random.Random(127)
    build(
        dest,
        "bench",
        {
            f"Équipe/{i:03}.txt": generator.randbytes(32000).hex().encode()
            for i in range(100)
        },
        "-m0=lzma2",
        "-md=1m",
        "-ms=on",
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
