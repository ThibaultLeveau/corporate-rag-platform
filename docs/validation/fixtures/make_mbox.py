"""Two synthetic messages share their visible envelope and attachment filenames."""

import base64
from pathlib import Path

SEPARATOR = b"From transport@atlas.example.com Tue Mar 17 08:00:00 2026\n"


def mailbox() -> bytes:
    note = Path("tests/data/support.eml").read_bytes()
    target = "France · Support P1 sous 15 minutes.\n\nINC-0427".encode()
    other = "Suisse · Support P1 sous 30 minutes.\n\nINC-0008".encode()
    first = note.replace(base64.b64encode(target), base64.b64encode(other)).replace(
        b"mail-782@", b"mail-781@"
    )
    assert base64.b64encode(other) in first and base64.b64encode(target) not in first
    return SEPARATOR + first + b"\n" + SEPARATOR + note


if __name__ == "__main__":
    Path("tests/data/support.mbox").write_bytes(mailbox())
