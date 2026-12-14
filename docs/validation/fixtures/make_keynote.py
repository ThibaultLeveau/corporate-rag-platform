# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["keynote-parser==1.14.5.0"]
# ///
"""Populate an empty Keynote table with synthetic prices and negative controls.

The input comes from psobot/keynote-parser under the MIT license. See
keynote-license.txt for attribution and the exact source revision.
"""

import plistlib
import sys
from copy import deepcopy
from hashlib import sha1, sha256
from io import BytesIO
from pathlib import Path
from struct import pack
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from keynote_parser.codec import IWAFile, import_version
from PIL import Image, ImageDraw, ImageFont

SOURCE = "e6fb9135e0edb1bd4ca5c7422b74aedc9872a0fb0100400b63a1a0a3c548a466"
OUTPUT = Path("tests/data/atlas.key")


def ident(value):
    return uuid5(NAMESPACE_URL, f"https://atlas.example.com/keynote/{value}")


def archives(file):
    for chunk in file.chunks:
        yield from chunk.archives


def fill_table(objects):
    tile = objects[10107]
    strings = objects[10108]
    rows = (
        ("Offre / Plan", "Tarif 2026 / Price 2026", "Durée / Term"),
        ("Pro France", "149 € HT", "12 mois"),
        ("Standard", "99 € HT", "6 mois"),
    )
    tile.numrows = tile.maxRow = tile.maxColumn = len(rows)
    tile.numCells = 9
    for index, values in enumerate(rows):
        objects[10137].headers[index].numberOfCells = len(rows)
        objects[10138].headers[index].numberOfCells = len(values)
        buf = bytearray()
        for value in values:
            key = strings.nextListID
            strings.entries.add(key=key, refcount=1, string=value)
            strings.nextListID += 1
            buf.extend(pack("<BB6xII", 5, 3, 8, key))
        tile.rowInfos.add(
            tile_row_index=index,
            cell_count=len(values),
            storage_version=5,
            cell_storage_buffer=bytes(buf),
            cell_offsets=pack("<4H", 0, 16, 32, 65535),
            cell_storage_buffer_pre_bnc="🤠".encode(),
            cell_offsets_pre_bnc="🤠".encode(),
            has_wide_offsets=False,
        )


def remap(message, mapping):
    if message.DESCRIPTOR.full_name == "TSP.Reference":
        message.identifier = mapping.get(message.identifier, message.identifier)
        return
    for field, value in message.ListFields():
        if field.message_type:
            for child in value if field.is_repeated else (value,):
                remap(child, mapping)


def duplicate_slide(files, segments, objects, *, capture=False):
    # The skipped slide owns its title and note and has no table.
    slide = deepcopy(files["Index/Slide-9368.iwa"])
    node = deepcopy(segments[9367])
    copies = [node, *archives(slide)]
    start = 13000 if capture else 12000
    mapping = {entry.header.identifier: start + i for i, entry in enumerate(copies)}
    for entry in copies:
        old = entry.header.identifier
        entry.header.identifier = mapping[old]
        obj = entry.objects[0]
        if old == 9367:
            obj.isSkipped = not capture
        if old == 9368:
            del obj.owned_drawables[1:]
            del obj.drawables_z_order[1:]
            obj.ClearField("infos_using_object_placeholder_geometry")
        if old == 9370:
            obj.text[0] = "Atlas" if capture else "MASKED-SLIDE 900"
        refs = entry.header.message_infos[0].object_references
        refs[:] = [mapping.get(x, x) for x in refs if x != 10133]
        remap(obj, mapping)
    files["Index/Document.iwa"].chunks[0].archives.append(node)
    files[f"Index/Slide-{start + 1}.iwa"] = slide
    show = objects[9409]
    show.slideTree.slides.insert(
        0, type(show.slideTree.slides[0])(identifier=mapping[9367])
    )
    segments[9409].header.message_infos[0].object_references.append(mapping[9367])
    metadata = objects[2]
    metadata.last_object_identifier = max(mapping.values())
    parts = {p.identifier: p for p in metadata.components}
    parts[1].external_references.add(component_identifier=mapping[9368])
    duplicate = metadata.components.add()
    duplicate.CopyFrom(parts[9368])
    duplicate.identifier = mapping[9368]
    duplicate.locator = f"Slide-{start + 1}"
    for index, ref in reversed(list(enumerate(duplicate.external_references))):
        if ref.object_identifier == 10133:
            del duplicate.external_references[index]
    for entry in [
        *duplicate.object_uuid_map_entries,
        parts[1].object_uuid_map_entries.add(identifier=9367),
    ]:
        entry.identifier = mapping[entry.identifier]
        uid = ident(entry.identifier).int
        entry.uuid.lower = uid & ((1 << 64) - 1)
        entry.uuid.upper = uid >> 64


def add_pictures(files, objects):
    types, _, _ = import_version()
    file = files["Index/Slide-13001.iwa"]
    slide = next(archives(file))
    assert slide.header.identifier == 13001
    metadata = objects[2]
    part = next(p for p in metadata.components if p.identifier == 13001)
    part.external_references.add(component_identifier=9410, object_identifier=8772)
    result = {}

    def image(n, x, width, label, name):
        data_id = n - 13000
        bitmap = Image.new("RGB", (width, 320), "white")
        if label:
            draw = ImageDraw.Draw(bitmap)
            for left, text in [(40, label), (875, "SECRET 777")]:
                draw.text(
                    (left, 66), text, font=ImageFont.load_default(size=55), fill="black"
                )
        output = BytesIO()
        bitmap.save(output, format="PNG")
        raw = output.getvalue()
        filename = f"{name}-{data_id}.png"
        result["Data/" + filename] = raw
        # The file format uses SHA-1 for its media table.
        metadata.datas.add(
            identifier=data_id,
            digest=sha1(raw, usedforsecurity=False).digest(),
            preferred_file_name=name + ".png",
            file_name=filename,
        )
        part.data_references.add(data_identifier=data_id)
        entry = deepcopy(slide)
        entry.header.identifier = n
        info = entry.header.message_infos[0]
        info.type = 3005
        info.object_references[:] = [8772]
        info.data_references[:] = [data_id]
        picture = types[3005]()
        picture.super.parent.identifier = 13001
        picture.super.accessibility_description = "SECRET 888"
        geo = picture.super.geometry
        geo.position.x = x
        geo.position.y = 408
        geo.size.width = width
        geo.size.height = 320
        geo.flags = 3
        geo.angle = 0
        picture.style.identifier = 8772
        picture.originalSize.CopyFrom(geo.size)
        picture.naturalSize.CopyFrom(geo.size)
        picture.data.identifier = data_id
        entry.objects[0] = picture
        file.chunks[0].archives.append(entry)
        slide.header.message_infos[0].object_references.append(n)
        slide.objects[0].owned_drawables.add(identifier=n)
        slide.objects[0].drawables_z_order.add(identifier=n)
        uid = ident(n).int
        new = part.object_uuid_map_entries.add(identifier=n)
        new.uuid.lower = uid & ((1 << 64) - 1)
        new.uuid.upper = uid >> 64
        metadata.last_object_identifier = n

    image(13500, 200, 1400, "P1 sous 15 minutes", "capture")
    image(13501, 1000, 600, "", "cover")
    return result


def build(source, capture=False):
    if sha256(source.read_bytes()).hexdigest() != SOURCE:
        raise ValueError("Unexpected empty table template")
    with ZipFile(source) as package:
        files = {
            name: IWAFile.from_buffer(package.read(name), name)
            for name in package.namelist()
            if name.endswith(".iwa")
        }
        props = plistlib.loads(package.read("Metadata/Properties.plist"))
    segments = {a.header.identifier: a for f in files.values() for a in archives(f)}
    objects = {i: a.objects[0] for i, a in segments.items()}
    for key in ("shareUUID", "documentUUID", "versionUUID"):
        props[key] = str(ident(key)).upper()

    # Strip the embedded thumbnails and leave only built-in style references.
    for index in (9355, 9367):
        objects[index].ClearField("thumbnails")
        objects[index].ClearField("thumbnailSizes")
        objects[index].thumbnailsAreDirty = True
        segments[index].header.message_infos[0].ClearField("data_references")
    for n in (210, 223):
        for i, data in enumerate(objects[2].datas):
            if data.identifier == n:
                del objects[2].datas[i]
                break
        for part in objects[2].components:
            for i, ref in enumerate(part.data_references):
                if ref.data_identifier == n:
                    del part.data_references[i]
                    break

    objects[9370].text.append("Offres Atlas")
    objects[9371].super.super.super.geometry.position.y = 4
    objects[10133].super.geometry.position.y = 200
    slide = objects[9368]
    for refs in (slide.owned_drawables, slide.drawables_z_order):
        refs.add(identifier=10133)
        refs[0].identifier = 9371
    duplicate_slide(files, segments, objects)
    if capture:
        duplicate_slide(files, segments, objects, capture=True)
    objects[9367].hasNote = True
    objects[9377].text.append("MASKED-NOTE 809 €")
    fill_table(objects)
    content = {
        "Metadata/Properties.plist": plistlib.dumps(props, fmt=plistlib.FMT_BINARY),
        "Metadata/DocumentIdentifier": props["documentUUID"].encode(),
    }
    if capture:
        content.update(add_pictures(files, objects))
    for name, file in files.items():
        data = file.to_buffer()
        for segment in archives(IWAFile.from_buffer(data, name)):
            for message in segment.objects:
                if not message.IsInitialized():
                    raise ValueError(message.FindInitializationErrors())
        content[name] = data
    target = OUTPUT.with_name("capture.key") if capture else OUTPUT
    with ZipFile(target, "w") as archive:
        for name, raw in sorted(content.items()):
            archive.writestr(ZipInfo(name), raw, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    build(Path(sys.argv[1]), sys.argv[2:] == ["capture"])
