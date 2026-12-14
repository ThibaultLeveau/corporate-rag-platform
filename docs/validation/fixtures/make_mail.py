"""Build the same RFC 5322 message on every run, without mailbox access."""

from email import policy
from email.message import EmailMessage
from pathlib import Path


def message() -> bytes:
    note = EmailMessage(policy=policy.default)
    note["From"] = "Léa Martin <lea@atlas.example.com>"
    note["Date"] = "Tue, 17 Mar 2026 09:00:00 +0100"
    note["To"] = "Operations <operations@atlas.example.com>"
    note["Bcc"] = "MASKED <hidden@atlas.example.com>"
    note["Subject"] = "Atlas · Permanence"
    note["Message-ID"] = "<mail-782@atlas.example.com>"
    note["X-Internal-Comment"] = "MASKED"
    note.set_content(
        "Consulter la fiche du pays concerné.\n\nRéférence MAIL-782.",
        cte="quoted-printable",
    )
    note.add_alternative("<p>MASKED</p>", subtype="html")
    note.set_boundary("atlas-alternatives")
    for content in (
        "Belgique · Support P1 sous 45 minutes.\n\nINC-0472",
        "France · Support P1 sous 15 minutes.\n\nINC-0427",
    ):
        note.add_attachment(
            content.encode(),
            maintype="text",
            subtype="plain",
            filename="Délais.txt",
            params={"charset": "utf-8"},
        )
    note.set_boundary("atlas-attachments")
    return note.as_bytes()


if __name__ == "__main__":
    (Path("tests/data") / "support.eml").write_bytes(message())
