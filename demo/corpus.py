"""Read the checked-in Markdown editions. Content generation is never part of replay."""

import base64
import hashlib
from dataclasses import dataclass
from pathlib import Path

from service import schemas as s

NAME = "Boucle d’Ouest · Démo"
BRANCHES = {
    "RES": "Réseau et ateliers",
    "CLI": "Clients et partenariats",
    "SYS": "Systèmes et produit",
    "RSC": "Ressources et engagements",
}
TEAMS = {
    "TRN": ("RES", "Tournées et quais"),
    "ATG": ("RES", "Lavage et maintenance"),
    "QUA": ("RES", "Qualité et traçabilité"),
    "VEN": ("CLI", "Offres et grands comptes"),
    "REL": ("CLI", "Relation usagers"),
    "COM": ("CLI", "Communication locale"),
    "DEV": ("SYS", "Applications et mobilité"),
    "DAT": ("SYS", "Données et pilotage"),
    "FIN": ("RSC", "Contrôle de gestion"),
    "ACH": ("RSC", "Achats et fournisseurs"),
    "RHU": ("RSC", "Formation et vie interne"),
}
TOPICS = (
    "Keravel",
    "Traverse",
    "Brume",
    "Ardoise",
    "Balise",
    "Escale",
    "Lanternes",
    "Dunes",
    "Rezé",
    "Cesson",
)


@dataclass(frozen=True)
class Source:
    code: str
    title: str
    raw: bytes

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.raw).hexdigest()

    @property
    def tags(self) -> list[str]:
        return sorted(
            [
                "boucle-2026",
                self.code.lower(),
                *(topic.lower() for topic in TOPICS if topic.encode() in self.raw),
            ]
        )

    def publication(self, scope: s.Scope) -> s.Publication:
        return s.Publication(
            **scope.model_dump(),
            title=self.title,
            format="md",
            sha256=self.digest,
            content=base64.b64encode(self.raw).decode("ascii"),
        )


def sources(*, original: bool = False) -> list[Source]:
    result = []
    sizes = {"BLO": 2, **dict.fromkeys(BRANCHES, 1), **dict.fromkeys(TEAMS, 8)}
    for code, count in sizes.items():
        for number in range(1, count + 1):
            ref = f"{code}-{number:02}"
            path = Path(__file__).with_name("corpus") / code / f"{ref}.md"
            if original and ref in {"COM-04", "QUA-07", "TRN-01"}:
                path = Path(__file__).with_name("original") / path.name
            if (
                path.is_symlink()
                or path.parent.is_symlink()
                or path.stat().st_size > 65536
            ):
                raise ValueError(ref)
            raw = path.read_bytes()
            body = raw.decode("utf-8")
            heading = body.partition("\n")[0]
            if not heading.startswith(f"# {ref} · ") or len(body.split()) < 700:
                raise ValueError(ref)
            result.append(Source(code, s.Title(title=heading[2:]).title, raw))
    return result
