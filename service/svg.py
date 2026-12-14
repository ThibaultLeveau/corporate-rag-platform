"""Extract only visible text from a deliberately passive SVG vocabulary."""

import re
from xml.etree import ElementTree as ET

from defusedxml.ElementTree import fromstring

from service import diagrams, svg_styles
from service.segments import clean

NS = "http://www.w3.org/2000/svg"
SUPPORTED = {
    "svg",
    "defs",
    "title",
    "desc",
    "metadata",
    "g",
    "rect",
    "line",
    "ellipse",
    "circle",
    "path",
    "polygon",
    "polyline",
    "text",
    "tspan",
}
ID = re.compile(r"[-A-Za-z0-9_.:]{1,128}")
# Keep the preview and transcript on the same glyph repertoire.
LETTERS = re.compile(
    r"[\x20-\x7e\xa0-\xac\xae-\xffıŒœʻʼˆ˚˜\u2002\u2009–—‘’‚“”„•…′″‹›⁄€™↑↓−]+"
)


def source(data: bytes) -> ET.Element:
    if len(data) > 8 * 1024**2:
        raise ValueError("parser_limit")
    text = data.decode("utf-8-sig")
    if re.search(r"<\?(?!xml\s)", text):
        raise ValueError("invalid_file")
    root = fromstring(text, forbid_dtd=True)
    if root.tag != "{" + NS + "}svg":
        raise ValueError("invalid_file")
    ids = set()
    size = 0
    for i, node in enumerate(root.iter()):
        size += sum(len(s) for s in node.attrib.values())
        if i >= 4096 or size > 512000 or len(node.attrib) > 64:
            raise ValueError("parser_limit")
        if (
            not node.tag.startswith("{" + NS + "}")
            or node.tag.split("}")[-1] not in SUPPORTED
        ):
            raise ValueError("invalid_file")
        ident = node.get("id")
        if ident is not None:
            if not ID.fullmatch(ident) or ident in ids:
                raise ValueError("invalid_file")
            ids.add(ident)
        if any(
            key.lower().startswith("on") or key.split("}")[-1] in ("href", "base")
            for key in node.attrib
        ):
            raise ValueError("invalid_file")
    return root


def label_text(raw: str) -> str:
    text = " ".join(clean(raw).split())
    if text and not LETTERS.fullmatch(text):
        raise ValueError("invalid_file")
    return text


def load(data: bytes) -> diagrams.Scene:
    root = source(data)
    w, h, transform = svg_styles.viewport(root)
    outer = ET.Element("svg", {"xmlns": NS, "width": str(w), "height": str(h)})
    canvas = ET.SubElement(outer, "g", {"transform": transform} if transform else {})
    scene = diagrams.Scene(outer, [])

    def visit(
        node: ET.Element,
        parents: tuple[ET.Element, ...],
        group_id: str | None = None,
        hidden: bool = False,
    ) -> None:
        if len(parents) > 32:
            raise ValueError("parser_limit")
        tag = node.tag.split("}")[-1]
        if tag in ("title", "desc", "metadata"):
            if len(node):
                raise ValueError("invalid_file")
            return
        if tag == "svg" and node is not root or tag == "tspan":
            raise ValueError("invalid_file")
        if tag == "defs":
            hidden = True
        props = svg_styles.presentation(node, tag)
        if (
            props.get("display") == "none"
            or props.get("visibility") in ("hidden", "collapse")
            or float(props.get("opacity", "1")) == 0
        ):
            hidden = True
        props.pop("display", None)
        shape = node.get("id", group_id)
        item = ET.Element("g" if tag in ("defs", "svg") else tag, props)
        if not hidden:
            parents[-1].append(item)
        if tag == "text":
            if not len(node):
                item.text = label_text(node.text or "")
                if not hidden and item.text:
                    scene.labels.append(diagrams.Label(item, parents, item.text, shape))
                return
            # One independently positioned run per line. Joining a
            # hidden span into a visible run would forge evidence.
            if (node.text or "").strip() or any((c.tail or "").strip() for c in node):
                raise ValueError("invalid_file")
            item.tag = "g"
            x = item.attrib.pop("x", None)
            y = item.attrib.pop("y", None)
            if "dx" in item.attrib or "dy" in item.attrib:
                raise ValueError("invalid_file")
            for child in node:
                if child.tag != "{" + NS + "}tspan" or len(child):
                    raise ValueError("invalid_file")
                if len(node) > 1 and (
                    "x" not in child.attrib or "y" not in child.attrib
                ):
                    raise ValueError("invalid_file")
                child.tag = "{" + NS + "}text"
                if x:
                    child.attrib.setdefault("x", x)
                if y:
                    child.attrib.setdefault("y", y)
                visit(child, (*parents, item), shape, hidden)
            return
        if (node.text or "").strip() or (len(node) and tag not in ("svg", "defs", "g")):
            raise ValueError("invalid_file")
        for child in node:
            if (child.tail or "").strip():
                raise ValueError("invalid_file")
            visit(child, (*parents, item), shape, hidden)

    visit(root, (canvas,))
    return scene
