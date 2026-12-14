"""Bound animated GIF decoding and identify still HEIF packages before rendering."""

from typing import BinaryIO

HEIF_STILL = {b"heic", b"heix", b"heim", b"heis", b"mif1"}
HEIF_SEQUENCE = {b"hevc", b"hevx", b"hevm", b"hevs", b"msf1"}
GIF_HEADERS = (b"GIF87a", b"GIF89a")
MAX_COMPOSITED = 96_000_000


def heif(header: bytes) -> bool:
    return header[4:8] == b"ftyp" and header[8:12] in HEIF_STILL | HEIF_SEQUENCE


def exact(stream: BinaryIO, size: int) -> bytes:
    data = stream.read(size)
    if len(data) != size:
        raise ValueError("invalid_file")
    return data


def prepare_heif(stream: BinaryIO) -> None:
    header = exact(stream, 16)
    if not heif(header):
        raise ValueError("invalid_file")
    size = int.from_bytes(header[:4], "big")
    if size > 4096:
        raise ValueError("parser_limit")
    if size < 16 or size % 4:
        raise ValueError("invalid_file")
    rest = exact(stream, size - 16)
    brands = {header[8:12], *(rest[i : i + 4] for i in range(0, len(rest), 4))}
    if brands & HEIF_SEQUENCE:
        raise ValueError("image_sequence")
    if brands & {b"avif", b"avis"}:
        raise ValueError("invalid_file")
    end = stream.seek(0, 2)
    stream.seek(size)
    # Timed tracks may coexist with a still poster. Never pass the poster
    # off as a complete document, even under a generic mif1 brand.
    for _ in range(4096):
        offset = stream.tell()
        if offset == end:
            break
        box = exact(stream, 8)
        length = int.from_bytes(box[:4], "big")
        if length == 1:
            length = int.from_bytes(exact(stream, 8), "big")
        elif length == 0:
            length = end - offset
        if (
            length < stream.tell() - offset
            or length > end - offset
            or box[4:] == b"ftyp"
        ):
            raise ValueError("invalid_file")
        if box[4:] == b"moov":
            raise ValueError("image_sequence")
        stream.seek(offset + length)
    else:
        raise ValueError("parser_limit")
    stream.seek(0)
    # Imported only inside the isolated image parser. Keep libheif's
    # security limits, skip auxiliary data and bound its decoding threads.
    from pillow_heif import register_heif_opener

    register_heif_opener(
        decode_threads=1, thumbnails=False, depth_images=False, aux_images=False
    )


def palette(stream: BinaryIO, flags: int) -> None:
    if flags & 128:
        exact(stream, 3 * (2 << (flags & 7)))


def gif_count(stream: BinaryIO, limit: int, maximum: int) -> int:
    # Pillow can treat a broken final frame as end of file. Count and bound
    # image descriptors before asking it to composite a single visible view.
    if exact(stream, 6) not in GIF_HEADERS:
        raise ValueError("invalid_file")
    width = int.from_bytes(exact(stream, 2), "little")
    height = int.from_bytes(exact(stream, 2), "little")
    if width * height > maximum or max(width, height) > 16000:
        raise ValueError("parser_limit")
    if not width or not height:
        raise ValueError("invalid_file")
    palette(stream, exact(stream, 3)[0])
    count = 0
    while True:
        marker = exact(stream, 1)
        if marker == b";":
            if not count or stream.read(1):
                raise ValueError("invalid_file")
            stream.seek(0)
            return count
        if marker == b",":
            count += 1
            if count > limit or count * width * height > MAX_COMPOSITED:
                raise ValueError("parser_limit")
            x, y, w, h = [int.from_bytes(exact(stream, 2), "little") for _ in range(4)]
            if not w or not h or x + w > width or y + h > height:
                raise ValueError("invalid_file")
            palette(stream, exact(stream, 1)[0])
            if not 2 <= exact(stream, 1)[0] <= 8:
                raise ValueError("invalid_file")
        elif marker == b"!":
            label = exact(stream, 1)[0]
            if label == 0xF9:
                control = exact(stream, 6)
                if control[0] != 4 or control[-1] or (control[1] >> 2) & 7 > 3:
                    raise ValueError("invalid_file")
                continue
            if label not in (0xFE, 0xFF):
                raise ValueError("invalid_file")
        else:
            raise ValueError("invalid_file")
        while length := exact(stream, 1)[0]:
            exact(stream, length)
