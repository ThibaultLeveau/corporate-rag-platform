# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["py7zr==1.1.4", "defusedxml==0.7.1"]
# ///
"""Measure the synthetic solid block only, one reader per invocation."""

import hashlib
import platform
import random
import resource
import statistics
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BENCH = "6a8db9eb24c83dbd950f5de8a7a28a27f849b8f26fa96a582b0f28978f7bed17"

REFERENCE = """
import sys,struct,unicodedata
from py7zr import SevenZipFile
from py7zr.io import BytesIOFactory

factory=BytesIOFactory(65536)
with SevenZipFile(sys.stdin.buffer,mode="r") as pack:
    pack.extractall(factory=factory)
for name,source in factory.products.items():
    path=unicodedata.normalize("NFC",name).encode()
    source.seek(0)
    data=source.read()
    sys.stdout.buffer.write(struct.pack(">III",len(path),len(data),0)+path+data)
"""


def main(archive: Path, reader: str) -> None:
    generator = random.Random(127)
    expected = {
        f"Équipe/{i:03}.txt": hashlib.sha256(
            generator.randbytes(32000).hex().encode()
        ).digest()
        for i in range(100)
    }
    commands = {
        "py7zr": ["-c", REFERENCE],
        "libarchive": ["service/archive_worker.py", "7z", "250", str(256 * 1024**2)],
    }
    delays = []
    with archive.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != BENCH:
            raise SystemExit("Expected the pinned synthetic 7-Zip benchmark.")
        for _ in range(20):
            with tempfile.TemporaryFile() as output:
                source.seek(0)
                start = time.perf_counter()
                subprocess.run(
                    [sys.executable, "-IB", *commands[reader]],
                    check=True,
                    stdin=source,
                    stdout=output,
                    env={},
                    timeout=10,
                )
                delays.append(time.perf_counter() - start)
                output.seek(0)
                actual = {}
                for _ in expected:
                    length, count, error = struct.unpack(">III", output.read(12))
                    assert not error
                    path = output.read(length).decode()
                    actual[path] = hashlib.sha256(output.read(count)).digest()
                assert actual == expected and not output.read(1)
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    print(
        platform.system(),
        platform.machine(),
        reader,
        archive.stat().st_size,
        "median_ms",
        round(statistics.median(delays) * 1000, 1),
        "p95_ms",
        round(sorted(delays)[18] * 1000, 1),
        "MiB_per_s",
        round(6400000 * 20 / 1024**2 / sum(delays), 1),
        "cpu_s",
        round(usage.ru_utime + usage.ru_stime, 2),
        "peak_KiB",
        round(usage.ru_maxrss / (1024 if sys.platform == "darwin" else 1)),
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
