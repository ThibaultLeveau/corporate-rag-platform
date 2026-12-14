"""Withdraw previous generic XML readings with unverified diagram content."""

import re

from sqlalchemy import Connection

from migrations import markup_previews
from service.text_sources import decode


def suspect(raw: bytes, tags: str) -> bool:
    # XML names are literal, including in namespace-qualified tags.
    # Do not parse XML inside the migration. False positives such as
    # comments are safe to re-read with the isolated current adapter.
    try:
        return bool(re.search(rf"(?:<|:)(?:{tags})(?=[\s/>])", decode(raw)))
    except ValueError:
        return True


def recheck(db: Connection, tags: str) -> None:
    markup_previews.recheck(
        db, ["xml", "dita", "ditamap"], lambda raw: suspect(raw, tags)
    )
