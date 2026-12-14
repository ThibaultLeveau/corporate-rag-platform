"""Map active PowerPoint slides to text, tables and visible image placements."""

from collections.abc import Iterator
from functools import partial
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from service import ooxml, slides
from service.packages import part, valid_path
from service.segments import MAX_COL, Row
from service.slide_images import (
    FULL,
    Bounds,
    Layout,
    Picture,
    Shape,
    clip,
    intersection,
)

NS = "http://schemas.openxmlformats.org/"
P = "{" + NS + "presentationml/2006/main}"
A = "{" + NS + "drawingml/2006/main}"
REL = "{" + NS + "officeDocument/2006/relationships}"


def flag(value: str) -> bool:
    if value not in ("0", "1", "false", "true"):
        raise ValueError("invalid_file")
    return value in ("1", "true")


def content(body: Element) -> str:
    lines: list[str] = []
    for paragraph in body.findall(A + "p"):
        words: list[str] = []
        for child in paragraph:
            if child.tag == A + "br":
                words.append("\n")
            elif child.tag in (A + "r", A + "fld"):
                words.append(child.findtext(A + "t") or "")
        lines.append("".join(words))
    return "\n".join(lines)


def grid(table: Element, block: int) -> Iterator[Row]:
    hidden = {
        index
        for index, col in enumerate(table.findall(A + "tblGrid/" + A + "gridCol"), 1)
        if int(col.attrib["w"]) <= 0
    }
    for row_index, row in enumerate(table.findall(A + "tr"), 1):
        values: dict[int, str] = {}
        if int(row.get("h", "1")) <= 0:
            continue
        for column, cell in enumerate(row.findall(A + "tc"), 1):
            if column > MAX_COL:
                raise ValueError("parser_limit")
            if column in hidden or any(
                flag(cell.get(key, "0")) for key in ("hMerge", "vMerge")
            ):
                continue
            body = cell.find(A + "txBody")
            if body is not None:
                values[column] = content(body)
        yield row_index, values


def one(node: Element, path: str) -> Element:
    found = node.findall(path)
    if len(found) != 1:
        raise ValueError("invalid_file")
    return found[0]


def asset(archive: ZipFile, path: str, ref: str) -> bytes:
    directory, _, filename = path.rpartition("/")
    links = part(archive, directory + "/_rels/" + filename + ".rels")
    matches = [rel for rel in links if rel.get("Id") == ref]
    if len(matches) != 1:
        raise ValueError("invalid_file")
    rel = matches[0]
    target = rel.attrib["Target"]
    if (
        rel.get("Type") != ooxml.REL + "/image"
        or rel.get("TargetMode", "Internal") != "Internal"
    ):
        raise ValueError("invalid_file")
    # Standard PowerPoint pictures use one level up from ppt/slides.
    if target.startswith("../media/") and directory == "ppt/slides":
        target = "ppt/" + target[3:]
    elif directory == "word" and target.startswith(("media/", "/word/media/")):
        target = target[1:] if target.startswith("/") else "word/" + target
    elif target.startswith("/ppt/media/") and directory == "ppt/slides":
        target = target[1:]
    else:
        raise ValueError("invalid_file")
    if not valid_path(target) or target.count("/") != 2 or "%" in target:
        raise ValueError("invalid_file")
    return archive.read(target)


def picture(
    archive: ZipFile, path: str, item: Element, *, namespace: str = P
) -> Picture:
    fill = one(item, namespace + "blipFill")
    blip = one(fill, A + "blip")
    geometry = one(item, namespace + "spPr")
    transform = one(geometry, A + "xfrm")
    stretch = one(fill, A + "stretch")
    fills = stretch.findall(A + "fillRect")
    if (
        blip.get(REL + "link") is not None
        or any(child.tag != A + "extLst" for child in blip)
        or any(el.tag.endswith(("}svgBlip", "}imgLayer")) for el in blip.iter())
        or any(
            child.tag not in (A + "blip", A + "stretch", A + "srcRect")
            for child in fill
        )
        or len(fill.findall(A + "srcRect")) > 1
        or len(fills) > 1
        or (not fills and namespace == P)
        or any(int(v) != 0 for rect in fills for v in rect.attrib.values())
        or any(child.tag != A + "fillRect" for child in stretch)
        or one(geometry, A + "prstGeom").get("prst") != "rect"
        or geometry.find(A + "custGeom") is not None
        or any(
            el.tag in {A + "videoFile", A + "audioFile", A + "quickTimeFile"}
            for el in item.iter()
        )
    ):
        raise ValueError("invalid_file")
    crop = fill.find(A + "srcRect")
    left, top, right, bottom = [
        int(crop.get(k, "0")) / 100000 if crop is not None else 0.0 for k in "ltrb"
    ]
    if min(left, top, right, bottom) < 0 or left + right >= 1 or top + bottom >= 1:
        raise ValueError("invalid_file")
    return Picture(
        partial(asset, archive, path, blip.attrib[REL + "embed"]),
        (left, top, 1 - right, 1 - bottom),
        flag(transform.get("flipH", "0")),
        flag(transform.get("flipV", "0")),
    )


def coordinates(transform: Element, *, child: bool = False) -> Bounds:
    start = one(transform, A + ("chOff" if child else "off"))
    size = one(transform, A + ("chExt" if child else "ext"))
    x, y = int(start.attrib["x"]), int(start.attrib["y"])
    w, h = int(size.attrib["cx"]), int(size.attrib["cy"])
    if max(map(abs, (x, y, w, h))) > 2**40 or min(w, h) < 0:
        raise ValueError("invalid_file")
    return x, y, x + w, y + h


def project(box: Bounds, frame: Bounds) -> Bounds:
    x, y, r, d = frame
    return (
        x + box[0] * (r - x),
        y + box[1] * (d - y),
        x + box[2] * (r - x),
        y + box[3] * (d - y),
    )


def shapes(
    archive: ZipFile,
    path: str,
    tree: Element,
    local: Bounds | None,
    frame: Bounds = FULL,
    depth: int = 0,
) -> Iterator[Shape]:
    if depth > 32:
        raise ValueError("parser_limit")
    for item in tree:
        if item.tag in {P + "nvGrpSpPr", P + "grpSpPr", P + "extLst"} or any(
            flag(prop.get("hidden", "0"))
            for meta in item
            if meta.tag.startswith(P + "nv")
            for prop in meta.findall(P + "cNvPr")
        ):
            continue
        group = item.tag == P + "grpSp"
        # A bitmap in a shape fill or an alternate representation is not
        # necessarily what the application displays. Reject an unknown mask.
        if (
            not group
            and item.tag != P + "pic"
            and (
                item.find(".//" + P + "pic") is not None
                or item.find(".//" + A + "blip") is not None
            )
        ):
            raise ValueError("invalid_file")
        selector = P + ("grpSpPr" if group else "spPr") + "/" + A + "xfrm"
        if item.tag == P + "graphicFrame":
            selector = P + "xfrm"
        transform = item.find(selector)
        box = None
        if local is not None and transform is not None:
            if len(item.findall(selector)) != 1:
                raise ValueError("invalid_file")
            if int(transform.get("rot", "0")) % 21600000:
                raise ValueError("invalid_file")
            box = project(clip(coordinates(transform), local), frame)
            if not intersection(box, FULL):
                continue
        if group:
            child = None
            if local and transform is not None:
                if flag(transform.get("flipH", "0")) or flag(
                    transform.get("flipV", "0")
                ):
                    raise ValueError("invalid_file")
                child = coordinates(transform, child=True)
                if child[0] >= child[2] or child[1] >= child[3]:
                    raise ValueError("invalid_file")
            yield from shapes(archive, path, item, child, box or frame, depth + 1)
            continue
        value: str | slides.Table | Picture | None = None
        if item.tag == P + "pic":
            if box is None:
                raise ValueError("invalid_file")
            value = picture(archive, path, item)
        elif item.tag in (P + "sp", P + "cxnSp"):
            body = item.find(P + "txBody")
            if body is not None:
                value = content(body)
        elif item.tag == P + "graphicFrame":
            table = item.find(A + "graphic/" + A + "graphicData/" + A + "tbl")
            if table is not None:
                value = slides.Table(partial(grid, table))
        yield Shape(box, value)


def layout(archive: ZipFile, number: int) -> Layout:
    name = ooxml.checked_main(archive, "pptx")
    root = part(archive, name, P + "presentation")
    references = ooxml.relationships(archive, name, "slide")
    order = [
        references[s.attrib[REL + "id"]]
        for s in root.findall(P + "sldIdLst/" + P + "sldId")
    ]
    total = len(order)
    if total > 300:
        raise ValueError("parser_limit")
    if not 1 <= number <= total or len(set(order)) != total:
        raise ValueError("invalid_file")
    path = order[number - 1]
    page = part(archive, path, P + "sld")
    if not flag(page.get("show", "1")):
        return Layout(number, total, (1, 1), [])
    tree = one(page, P + "cSld/" + P + "spTree")
    size = (1, 1)
    local: Bounds | None = None
    if tree.find(".//" + P + "pic") is not None:
        dims = one(root, P + "sldSz")
        w, h = int(dims.attrib["cx"]), int(dims.attrib["cy"])
        if not 0 < min(w, h) <= max(w, h) <= 2**31:
            raise ValueError("invalid_file")
        local = (0, 0, w, h)
        scale = 2600 / max(w, h)
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
    visible: list[Shape] = []
    for shape in shapes(archive, path, tree, local):
        if len(visible) >= 1200:
            raise ValueError("parser_limit")
        visible.append(shape)
    return Layout(number, total, size, visible)
