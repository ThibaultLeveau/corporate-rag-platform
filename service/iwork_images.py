"""Resolve only the data actually displayed by an iWork image object."""

from dataclasses import dataclass
from functools import cached_property, partial
from hashlib import sha1
from zipfile import ZipFile

from service.iwork import Archive, Message
from service.packages import valid_path
from service.slide_images import Picture


def unique(items: list[Message]) -> Message:
    if len(items) != 1:
        raise ValueError("invalid_file")
    return items[0]


def verify_style(graph: Archive, image: Message) -> None:
    if 3 not in image.fields:
        return
    key = image.reference(3)
    for _ in range(32):
        style = graph.read(key, 3016)
        if 11 in style.fields:
            props = style.child(11)
            if 2 in props.fields:
                # The only supported opacity is exactly 1.0 in binary32.
                if props.number(2) != 0x3F800000:
                    raise ValueError("invalid_file")
                return
        base = style.child(1)
        if 3 not in base.fields:
            return
        key = base.reference(3)
    raise ValueError("parser_limit")


@dataclass
class Media:
    package: ZipFile
    graph: Archive

    @cached_property
    def metadata(self) -> Message:
        entry = self.graph.objects[2]
        if entry.component not in ("Index/Metadata.iwa", "Metadata.iwa"):
            raise ValueError("invalid_file")
        return self.graph.read(2, 11006)

    def picture(self, owner: int, ident: int, info: Message) -> Picture:
        # Cropped, retouched and alternative versions can all coexist. The
        # primary local resource is the sole supported unambiguous reading.
        if (
            11 not in info.fields
            or any(k in info.fields for k in (2, 5, 10, 14, 15, 17, 19, 23))
            or info.number(22, 0)
            or info.number(7, 0)
        ):
            raise ValueError("invalid_file")
        verify_style(self.graph, info)
        resource = info.reference(11)
        if not resource or resource not in self.graph.objects[ident].resources:
            raise ValueError("invalid_file")
        component = unique(
            [p for p in self.metadata.children(3) if p.number(1) == owner]
        )
        link = unique([r for r in component.children(7) if r.number(1) == resource])
        if 2 in link.fields and not any(r.number(1) == ident for r in link.children(2)):
            raise ValueError("invalid_file")
        meta = unique(
            [
                entry
                for entry in self.metadata.children(4)
                if entry.number(1) == resource
            ]
        )
        if any(k in meta.fields for k in (5, 6, 7, 11, 12, 13, 99)):
            raise ValueError("invalid_file")
        name = meta.text(4)
        if (
            not valid_path(name)
            or "/" in name
            or not name.lower().endswith((".png", ".jpeg", ".jpg"))
        ):
            raise ValueError("invalid_file")
        return Picture(partial(self.read, name, meta.data(2)))

    def read(self, name: str, digest: bytes) -> bytes:
        path = "Data/" + name
        if path not in self.package.namelist():
            raise ValueError("invalid_file")
        data = self.package.read(path)
        # Compare the digest supplied by the format. The version and storage
        # checks use SHA-256 independently of the media table.
        signature = (
            b"\x89PNG\r\n\x1a\n" if name.lower().endswith(".png") else b"\xff\xd8\xff"
        )
        if (
            not data.startswith(signature)
            or sha1(data, usedforsecurity=False).digest() != digest
        ):
            raise ValueError("invalid_file")
        return data
