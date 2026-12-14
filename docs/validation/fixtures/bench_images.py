"""Run each method in a fresh process against the two generated scans."""

import resource
import sys
import time
from io import BytesIO
from pathlib import Path
from statistics import median

from PIL import Image, ImageSequence

method = sys.argv[1]
folder = Path(sys.argv[2])
gif = method.startswith("gif")
payload = (folder / ("shift.gif" if gif else "notice.heic")).read_bytes()
if method in ("gif-checked", "heif-checked"):
    from service.scans import frames
elif method == "pi":
    import pi_heif

    pi_heif.register_heif_opener(
        thumbnails=False, aux_images=False, depth_images=False, decode_threads=1
    )
elif method != "gif":
    raise ValueError(method)


def read():
    if method.endswith("-checked"):
        pages = [im for _, _, im in frames("gif" if gif else "heic", payload, 30)]
    else:
        with Image.open(BytesIO(payload), formats=["GIF" if gif else "HEIF"]) as image:
            pages = [frame.convert("L") for frame in ImageSequence.Iterator(image)]
    if gif:
        assert len(pages) == 3
        assert pages[1].getextrema() == (255, 255)
        assert pages[0].tobytes() != pages[-1].tobytes()
    else:
        assert len(pages) == 1
    image = pages[-1]
    assert image.size == (1400, 320)
    assert min(image.crop((0, 0, 660, 160)).tobytes()) < 30
    assert min(image.crop((0, 160, 1400, 320)).tobytes()) > 230


read()
durations = []
cpu = time.process_time()
for _ in range(50):
    start = time.perf_counter()
    read()
    durations.append((time.perf_counter() - start) * 1000)
print(
    method,
    "bytes",
    len(payload),
    "cpu ms",
    round(1000 * (time.process_time() - cpu), 1),
    "p50/p95 ms",
    round(median(durations), 2),
    round(sorted(durations)[47], 2),
    "peak RSS",
    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
)
