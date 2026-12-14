"""Exercise the sealed ZIP parser in the Linux worker without network or database."""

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
import zipfile


def run(mode: str) -> None:
    generator = random.Random(127)
    files = {
        f"Équipe/{i:03}.txt": generator.randbytes(32000).hex().encode()
        for i in range(100)
    }
    delays = []
    with tempfile.TemporaryFile() as sealed:
        with zipfile.ZipFile(sealed, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path, data in files.items():
                archive.writestr(path, data)
        size = sealed.tell()
        expected = {p: hashlib.sha256(d).digest() for p, d in files.items()}
        for _ in range(20):
            with tempfile.TemporaryFile() as output:
                sealed.seek(0)
                command = (
                    ["service/archive_worker.py", "zip", "250", str(256 * 1024**2)]
                    if mode == "binary"
                    else ["service/unpack.py"]
                )
                start = time.perf_counter()
                subprocess.run(
                    [sys.executable, "-IB", *command],
                    check=True,
                    stdin=sealed,
                    stdout=output,
                    env={},
                    timeout=10,
                )
                delays.append(time.perf_counter() - start)
                output.seek(0)
                result = {}
                for _ in files:
                    length, count = struct.unpack(">II", output.read(8))
                    if mode == "binary":
                        assert output.read(4) == bytes(4)
                    path = output.read(length).decode()
                    result[path] = hashlib.sha256(output.read(count)).digest()
                assert result == expected and not output.read(1)
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    print(
        platform.machine(),
        mode,
        size,
        "median_ms",
        round(statistics.median(delays) * 1000, 1),
        "p95_ms",
        round(sorted(delays)[18] * 1000, 1),
        "files_per_s",
        round(2000 / sum(delays), 1),
        "peak_KiB",
        peak,
    )


if __name__ == "__main__":
    if sys.platform != "linux" or sys.argv[1:] not in (["binary"], ["legacy"]):
        raise SystemExit("Run in the Linux worker with one reader name.")
    run(sys.argv[1])
