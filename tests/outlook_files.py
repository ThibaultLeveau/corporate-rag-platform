"""Build a synthetic CFB v3 note with real short and regular MAPI streams."""

import struct
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID


@dataclass
class Entry:
    name: str
    data: bytes | None = None
    children: list[int] = field(default_factory=list)
    left: int = -1
    right: int = -1
    child: int = -1
    first: int = -2
    black: int = 1


def build(entries: list[Entry]) -> bytes:
    mini = bytearray()
    fat: list[int] = [-3]
    mini_fat: list[int] = []
    regular = bytearray()

    def add(data: bytes, small: bool = False) -> int:
        links, sector, container = (
            (mini_fat, 64, mini) if small else (fat, 512, regular)
        )
        start = len(links)
        count = (len(data) + sector - 1) // sector
        if not count:
            return -2
        links.extend([*range(start + 1, start + count), -2])
        container.extend(data.ljust(count * sector, b"\x00"))
        return start

    def tree(ids: list[int], depth: int) -> int:
        if not ids:
            return -1
        center = len(ids) // 2
        key = ids[center]
        node = entries[key]
        node.black = int(depth > 0 or len(ids) == len(children))
        node.left = tree(ids[:center], depth - 1)
        node.right = tree(ids[center + 1 :], depth - 1)
        return key

    for item in entries:
        children = sorted(
            item.children,
            key=lambda key: (len(entries[key].name), entries[key].name.upper()),
        )
        item.child = tree(children, len(children).bit_length() - 1)
        if item.data is not None:
            item.first = add(item.data, len(item.data) < 4096)
    entries[0].first = add(bytes(mini))
    entries[0].data = bytes(mini)
    mini_map = add(struct.pack(f"<{len(mini_fat)}i", *mini_fat).ljust(512, b"\xff"))
    assert len(mini_fat) <= 128
    directory = bytearray()
    for i, entry in enumerate(entries):
        name = (entry.name + "\0").encode("utf-16le")
        kind = 5 if not i else 1 if entry.data is None else 2
        clsid = (
            UUID("00020d0b-0000-0000-c000-000000000046").bytes_le
            if not i
            else bytes(16)
        )
        directory.extend(
            struct.pack(
                "<64sHBBiii16s20xiQ",
                name,
                len(name),
                kind,
                entry.black,
                entry.left,
                entry.right,
                entry.child,
                clsid,
                0 if kind == 1 else entry.first,
                len(entry.data or b""),
            )
        )
    first = add(bytes(directory))
    assert len(fat) <= 128
    header = (
        bytes.fromhex("d0cf11e0a1b11ae1")
        + bytes(16)
        + struct.pack(
            "<HHHHH6xIIIIIIiIII",
            62,
            3,
            0xFFFE,
            9,
            6,
            0,
            1,
            first,
            0,
            4096,
            mini_map,
            1,
            0xFFFFFFFE,
            0,
            0,
        )
    )
    return (
        header.ljust(512, b"\xff")
        + struct.pack(f"<{len(fat)}i", *fat).ljust(512, b"\xff")
        + regular
    )


def message(
    files: list[tuple[str, bytes]] | None = None,
    *,
    html: bool = False,
    method: int = 1,
    hidden: bool = False,
    flags: int = 0,
    broken: bool = False,
) -> bytes:
    if files is None:
        files = [
            (
                "Délais.txt",
                f"{country} · Support P1 sous {minutes} minutes.\n\n{ticket}".encode(),
            )
            for country, minutes, ticket in [
                ("Belgique", 45, "INC-0472"),
                ("France", 15, "INC-0427"),
            ]
        ]
    entries = [Entry("Root Entry")]

    def insert(parent: int, entry: Entry) -> int:
        idx = len(entries)
        entries[parent].children.append(idx)
        entries.append(entry)
        return idx

    def properties(key: int, values: dict[int, bytes | str | int]) -> None:
        header = bytes(8)
        if not key:
            header += struct.pack("<IIII8x", 0, len(files), 0, len(files))
        for tag, item in values.items():
            if isinstance(item, int):
                value = item
            else:
                raw = item.encode("utf-16le") if isinstance(item, str) else item
                value = len(raw) + (2 if isinstance(item, str) else 0)
                if broken and key and tag == 0x37010102:
                    value += 1
                insert(key, Entry(f"__substg1.0_{tag:08X}", raw))
            header += struct.pack("<IIQ", tag, 6, value)
        insert(key, Entry("__properties_version1.0", header))

    fields: dict[int, bytes | str | int] = {
        0x340D0003: 0x40000,
        0x001A001F: "IPM.Note",
        0x0037001F: "Atlas · Permanence",
        0x0C1A001F: "Léa Martin",
        0x5D01001F: "lea@atlas.example.com",
        0x00390040: 134182080000000000,
        0x0E02001F: "MASKED <hidden@atlas.example.com>",
        0x3FDE0003: 65001,
        0x0E070003: 0x10,
    }
    if html:
        fields[0x10130102] = (
            "<p>Consulter la fiche du pays concerné.</p><script>MASKED</script><div hidden>MASKED</div><p>Référence MAIL-782.</p>".encode()
        )
    else:
        fields[0x1000001F] = (
            "Consulter la fiche du pays concerné.\r\n\r\nRéférence MAIL-782."
        )
    properties(0, fields)
    for i, (name, raw) in enumerate(files):
        folder = insert(0, Entry(f"__attach_version1.0_#{i:08X}"))
        properties(
            folder,
            {
                0x0E210003: i,
                0x37050003: method,
                0x7FFE000B: int(hidden),
                0x37140003: flags,
                0x3707001F: name,
                0x37010102: raw,
            },
        )
    return build(entries)


if __name__ == "__main__":
    (Path("tests/data") / "support.msg").write_bytes(message())
