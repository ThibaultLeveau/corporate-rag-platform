# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["keynote-parser==1.14.5.0"]
# ///
"""Populate the MIT-licensed blank python-pages template with synthetic evidence.

See pages-license.txt for attribution. The template hash pins its stylesheet,
layout and object identifiers. Only the typed iWork objects below are changed.
"""

import sys
import warnings
from copy import deepcopy
from hashlib import sha1, sha256
from io import BytesIO
from pathlib import Path
from struct import pack
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from keynote_parser.codec import IWAFile, UnknownArchiveWarning, import_version
from PIL import Image, ImageDraw, ImageFont

SOURCE = "119f75f752e0fda0123b4d65015a90a6bbaf86d73b5e725d283257e9dfccb89c"
BODY = 1732514
STYLES = 1732588
ATTACHMENT = 44986690
TEXT = 1731486
HEADING = 1731477
SUBHEADING = 1731478
BULLET = 1731457
NONE = 1731456
FOOTNOTE = 1731497
MARK = "\ufffc"


def placed(geometry, width, height):
    geometry.position.x = geometry.position.y = 0
    geometry.size.width = width
    geometry.size.height = height
    geometry.flags = 3
    geometry.angle = 0


class Example:
    def __init__(self, source):
        if sha256(source.read_bytes()).hexdigest() != SOURCE:
            raise ValueError("Unexpected Pages template")
        with ZipFile(source) as package:
            self.data = {
                k: package.read(k)
                for k in package.namelist()
                if not k.startswith("preview")
            }
        # The unmodified TP root and settings are opaque to keynote-parser.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UnknownArchiveWarning)
            self.files = {
                k: IWAFile.from_buffer(self.data[k], k)
                for k in ["Index/Document.iwa", "Index/Metadata.iwa"]
            }
        self.types, _, _ = import_version()
        self.segments = {
            s.header.identifier: s
            for f in self.files.values()
            for chunk in f.chunks
            for s in chunk.archives
        }
        self.meta = self.obj(2)
        self.component = next(p for p in self.meta.components if p.identifier == 1)
        self.story = self.obj(BODY)
        self.story.ClearField("table_para_style")
        self.story.ClearField("table_para_starts")
        self.story.ClearField("table_list_style")

    def obj(self, key):
        return self.segments[key].objects[0]

    def refer(self, owner, *targets):
        refs = self.segments[owner].header.message_infos[0].object_references
        for key in targets:
            if key not in refs:
                refs.append(key)

    def new(self, key, kind, *targets):
        assert key not in self.segments
        entry = deepcopy(self.segments[ATTACHMENT])
        entry.header.identifier = key
        message = entry.header.message_infos[0]
        message.type = kind
        message.object_references[:] = targets
        entry.objects[0] = self.types[kind]()
        self.segments[key] = entry
        self.files["Index/Document.iwa"].chunks[0].archives.append(entry)
        uuid = self.component.object_uuid_map_entries.add(identifier=key).uuid
        uid = uuid5(NAMESPACE_URL, "urn:atlas:pages:" + str(key)).int
        uuid.lower = uid & ((1 << 64) - 1)
        uuid.upper = uid >> 64
        self.meta.last_object_identifier = max(key, self.meta.last_object_identifier)
        return entry.objects[0]

    def paragraph(self, line, style=TEXT, listing=NONE):
        story = self.story
        start = len(story.text[0].encode("utf-16le")) // 2
        story.text[0] += line + "\n"
        story.table_para_style.entries.add(
            character_index=start
        ).object.identifier = style
        story.table_list_style.entries.add(
            character_index=start
        ).object.identifier = listing
        story.table_para_starts.entries.add(character_index=start, first=0, second=0)
        self.refer(BODY, style, listing)
        return start + line.find(MARK)

    def note(self, position, key, text):
        story = self.new(key, 2001, STYLES, FOOTNOTE)
        story.kind = 2
        story.style_sheet.identifier = STYLES
        story.in_document = True
        story.text.append(text)
        story.table_para_style.entries.add(
            character_index=0
        ).object.identifier = FOOTNOTE
        note = self.new(key + 1, 2008, key)
        note.super.kind = 2
        note.contained_storage.identifier = key
        self.story.table_footnote.entries.add(
            character_index=position
        ).object.identifier = key + 1
        self.refer(BODY, key + 1)

    def place(self, key):
        index = self.paragraph(MARK)
        self.story.table_attachment.entries.add(
            character_index=index
        ).object.identifier = key
        self.refer(BODY, key)

    def table(self):
        drawing = self.new(45000001, 2003, 45000002)
        drawing.drawable.identifier = 45000002
        info = self.new(45000002, 6000, BODY, 45000003)
        info.super.parent.identifier = BODY
        placed(info.super.geometry, 360, 64)
        info.tableModel.identifier = 45000003
        model = self.new(45000003, 6001)
        model.table_id = str(uuid5(NAMESPACE_URL, "urn:atlas:pages:table")).upper()
        model.table_name = "Atlas"
        model.table_name_enabled = False
        model.table_style.identifier = 1731694
        for i, role in enumerate(("body", "header_row", "header_column", "footer_row")):
            getattr(model, role + "_text_style").identifier = TEXT
            getattr(model, role + ("_cell" if not i else "") + "_style").identifier = (
                1731695 + i
            )
        model.number_of_rows = model.number_of_columns = 2
        model.number_of_header_rows = 1
        model.default_row_height = 32
        model.default_column_width = 180
        store = model.base_data_store
        store.rowHeaders.bucketHashFunction = 256
        store.rowHeaders.buckets.add(identifier=45000004)
        store.columnHeaders.identifier = 45000005
        for key, size in [(45000004, 32), (45000005, 180)]:
            headers = self.new(key, 6006)
            headers.bucketHashFunction = 256
            for index in range(2):
                headers.headers.add(
                    index=index, size=size, hidingState=0, numberOfCells=2
                )
        store.nextRowStripID = store.nextColumnStripID = 2
        for tree in (store.rowTileTree, store.columnTileTree):
            tree.nodes.add(key=0, value=0)
        store.tiles.tile_size = 256
        store.tiles.tiles.add(tileid=0).tile.identifier = 45000006
        for i, (name, kind) in enumerate(
            [
                ("stringTable", 1),
                ("styleTable", 4),
                ("formula_table", 3),
                ("format_table_pre_bnc", 2),
            ]
        ):
            key = 45000007 + i
            getattr(store, name).identifier = key
            values = self.new(key, 6005)
            values.listType = kind
            values.nextListID = 1
        strings = self.obj(45000007)
        tile = self.new(45000006, 6002)
        tile.maxRow = tile.maxColumn = tile.numrows = 2
        tile.numCells = 4
        tile.storage_version = 5
        tile.last_saved_in_BNC = True
        for idx, row in enumerate(
            [("Offre / Plan", "Délai / Delay"), ("Opale", "12 heures")]
        ):
            raw = bytearray()
            for value in row:
                key = strings.nextListID
                strings.nextListID += 1
                strings.entries.add(key=key, refcount=1, string=value)
                raw.extend(pack("<BB6xII", 5, 3, 8, key))
            tile.rowInfos.add(
                tile_row_index=idx,
                cell_count=2,
                storage_version=5,
                cell_storage_buffer=bytes(raw),
                cell_offsets=pack("<2H", 0, 16),
                cell_storage_buffer_pre_bnc=b"",
                cell_offsets_pre_bnc=b"",
                has_wide_offsets=False,
            )
        self.refer(45000003, TEXT, *range(1731694, 1731699), *range(45000004, 45000011))
        self.place(45000001)

    def support(self):
        self.paragraph("Atlas Belgique", HEADING)
        self.paragraph("Escalade", SUBHEADING)
        self.paragraph("Support P1 sous 45 minutes.")
        self.paragraph("Atlas France", HEADING)
        self.paragraph("Escalade", SUBHEADING)
        self.note(
            self.paragraph("Support P1 sous 15 minutes." + MARK),
            45000021,
            "Référence INC-0427",
        )
        self.paragraph("Contacter la permanence.", TEXT, BULLET)
        self.note(
            self.paragraph("Archiver le dossier." + MARK, TEXT, BULLET),
            45000023,
            "Conservation 90 jours",
        )
        self.table()

    def capture(self):
        self.paragraph("Support Atlas", HEADING)
        self.paragraph("Escalade")
        self.place(ATTACHMENT)
        self.paragraph("Contacter la permanence.")
        bitmap = Image.new("RGB", (840, 320), "white")
        ImageDraw.Draw(bitmap).text(
            (40, 66),
            "P1 sous 15 minutes",
            fill="black",
            font=ImageFont.load_default(size=55),
        )
        output = BytesIO()
        bitmap.save(output, format="PNG")
        raw = output.getvalue()
        pic = self.obj(44986547)
        pic.ClearField("traced_path")
        placed(pic.super.geometry, 420, 160)
        pic.super.accessibility_description = "SECRET 888"
        pic.originalSize.CopyFrom(pic.super.geometry.size)
        pic.naturalSize.width = 840
        pic.naturalSize.height = 320
        resource = next(p for p in self.meta.datas if p.identifier == 24)
        self.data["Data/" + resource.file_name] = raw
        # The iWork data table uses a SHA-1 checksum.
        resource.digest = sha1(raw, usedforsecurity=False).digest()
        resource.materialized_length = len(raw)
        resource.ClearField("attributes")

    def write(self, stem):
        self.story.text[0] = self.story.text[0].removesuffix("\n")
        for key in [BODY, *[i for i in self.segments if i >= 45000000]]:
            assert self.obj(key).IsInitialized()
        for name, f in self.files.items():
            self.data[name] = f.to_buffer()
        with ZipFile(Path("tests/data") / (stem + ".pages"), "w") as out:
            for name, data in self.data.items():
                out.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    for stem in ("support", "capture"):
        example = Example(Path(sys.argv[1]))
        getattr(example, stem)()
        example.write(stem)
