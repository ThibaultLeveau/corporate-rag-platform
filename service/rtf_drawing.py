"""An inline RTF picture has one active bitmap and a crop in goal-size twips."""

from io import BytesIO

from PIL import Image

from service import scans
from service.rtf_syntax import Binary, Control, Group
from service.slide_images import Picture
from service.word_blocks import Graphic
from service.word_drawing import fitted

KINDS = {"pngblip": "PNG", "jpegblip": "JPEG"}
GEOMETRY = {
    "picw",
    "pich",
    "picwgoal",
    "pichgoal",
    "picscalex",
    "picscaley",
    "piccropl",
    "piccropr",
    "piccropt",
    "piccropb",
}


def graphic(group: Group) -> Graphic | None:
    if group.name == "shppict":
        if any(
            isinstance(c, Binary)
            or (isinstance(c, bytes) and c.strip())
            or (isinstance(c, Control) and c.name not in {"*", "shppict"})
            for c in group.items
        ):
            raise ValueError("invalid_file")
        active = [c for c in group.items if isinstance(c, Group)]
        if len(active) != 1 or active[0].name != "pict":
            raise ValueError("invalid_file")
        group = active[0]
    values: dict[str, int] = {}
    encoding = None
    raw = None
    encoded = bytearray()
    for item in group.items:
        if isinstance(item, Group):
            if item.name not in {"blipuid", "bliptag"}:
                raise ValueError("invalid_file")
        elif isinstance(item, Binary):
            if raw is not None or encoded:
                raise ValueError("invalid_file")
            raw = item.data
        elif isinstance(item, bytes):
            if not item.strip():
                continue
            if raw is not None:
                raise ValueError("invalid_file")
            encoded.extend(item)
        elif item.name in KINDS:
            if encoding is not None:
                raise ValueError("invalid_file")
            encoding = KINDS[item.name]
        elif item.name in GEOMETRY:
            if item.name in values or item.argument is None or item.value < 0:
                raise ValueError("invalid_file")
            values[item.name] = item.value
        elif item.name not in {"pict", "bliptag", "blipupi", "*", "b", "i"}:
            raise ValueError("invalid_file")
    if encoding is None:
        # Legacy, opaque binary groups with no type or size have no displayable picture.
        if raw is not None and not values:
            return None
        raise ValueError("invalid_file")
    data = raw if raw is not None else bytes.fromhex(encoded.decode("ascii"))
    with Image.open(BytesIO(data), formats=(encoding,)) as raster:
        width, height = raster.size
        if width * height > scans.MAX_PIXELS or max(width, height) > 16000:
            raise ValueError("parser_limit")
        if getattr(raster, "n_frames", 1) != 1 or raster.getexif().get(274, 1) != 1:
            raise ValueError("invalid_file")
    if values.get("picw", width) != width or values.get("pich", height) != height:
        raise ValueError("invalid_file")
    crop = [values.get("piccrop" + side, 0) for side in "ltrb"]
    if any(crop) and not {"picwgoal", "pichgoal"} <= values.keys():
        raise ValueError("invalid_file")
    if ("picwgoal" in values) != ("pichgoal" in values):
        raise ValueError("invalid_file")
    w = values.get("picwgoal", width)
    h = values.get("pichgoal", height)
    left, top, right, bottom = crop
    if left + right >= w or top + bottom >= h:
        raise ValueError("invalid_file")
    sx, sy = values.get("picscalex", 100), values.get("picscaley", 100)
    if not 0 < sx <= 1000 or not 0 < sy <= 1000:
        raise ValueError("invalid_file")
    area = (left / w, top / h, (w - right) / w, (h - bottom) / h)
    return Graphic(
        Picture(lambda: data, area, formats=(encoding,)),
        fitted((w - left - right) * sx, (h - top - bottom) * sy),
    )
