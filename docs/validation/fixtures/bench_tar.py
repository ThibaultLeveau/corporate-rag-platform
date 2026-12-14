"""Compare standard decoding of trusted synthetic data with the archive process."""

import gzip
import hashlib
import io
import platform
import random
import resource
import statistics
import struct
import subprocess
import sys
import tarfile
import tempfile
import time

# Only the fixed corpus generated below may reach this unbounded baseline.
BASELINE = """
import gzip,sys,struct,tarfile

def emit(name,data):
    name=name.encode()
    sys.stdout.buffer.write(struct.pack(">III",len(name),len(data),0)+name+data)

if sys.argv[1]=="gz":
    with gzip.GzipFile(fileobj=sys.stdin.buffer,mode="rb") as stream:
        emit("entry",stream.read())
else:
    with tarfile.open(fileobj=sys.stdin.buffer,mode="r:*") as archive:
        for member in archive:
            with archive.extractfile(member) as stream:
                emit(member.name,stream.read())
"""


def run(kind: str, mode: str) -> None:
    generator = random.Random(127)
    files = {
        f"Équipe/{i:03}.txt": generator.randbytes(32000).hex().encode()
        for i in range(100)
    }
    if kind == "gz":
        files = {"entry": b"".join(files.values())}
        payload = files["entry"]
    else:
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w:", format=tarfile.PAX_FORMAT) as pack:
            for path, data in files.items():
                member = tarfile.TarInfo(path)
                member.size = len(data)
                pack.addfile(member, io.BytesIO(data))
        payload = raw.getvalue()
    if kind != "tar":
        payload = gzip.compress(payload, mtime=0)
    expected = {p: hashlib.sha256(d).digest() for p, d in files.items()}
    delays = []
    with tempfile.TemporaryFile() as sealed:
        sealed.write(payload)
        for _ in range(20):
            with tempfile.TemporaryFile() as output:
                sealed.seek(0)
                command = (
                    ["service/archive_worker.py", kind, "250", str(256 * 1024**2)]
                    if mode == "binary"
                    else ["-c", BASELINE, kind]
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
                    length, count, error = struct.unpack(">III", output.read(12))
                    assert not error
                    name = output.read(length).decode()
                    result[name] = hashlib.sha256(output.read(count)).digest()
                assert result == expected and not output.read(1)
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    print(
        platform.machine(),
        kind,
        mode,
        len(payload),
        "median_ms",
        round(statistics.median(delays) * 1000, 1),
        "p95_ms",
        round(sorted(delays)[18] * 1000, 1),
        "MiB_per_s",
        round(6400000 * 20 / 1024**2 / sum(delays), 1),
        "peak_KiB",
        peak,
    )


if __name__ == "__main__":
    if (
        sys.platform != "linux"
        or len(sys.argv) != 3
        or sys.argv[1] not in {"tar", "tar.gz", "tgz", "gz"}
        or sys.argv[2] not in {"baseline", "binary"}
    ):
        raise SystemExit("Run in the Linux worker with one container and reader name.")
    run(*sys.argv[1:])
