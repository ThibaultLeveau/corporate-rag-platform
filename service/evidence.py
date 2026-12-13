"""Conservative checks on numeric tokens in a provider's verbatim citation."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

# Read IDs as complete tokens. Never accept a 5 sliced out of 15, or use
# an unrelated number elsewhere on the page to validate an amount.
TOKENS = re.compile(
    r"(?P<label>[^\W\d_]\w*(?:[-./]\w+)*)|(?P<amount>[+\-−]?\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)*)"
)
UNITS = {
    "seconds": ("s", "sec", "second", "seconds", "seconde", "secondes"),
    "minutes": ("min", "mins", "minute", "minutes"),
    "hours": ("h", "hr", "hrs", "heure", "heures", "hour", "hours"),
    "days": ("jour", "jours", "day", "days"),
    "weeks": ("semaine", "semaines", "week", "weeks"),
    "months": ("mois", "month", "months"),
    "years": ("an", "ans", "année", "années", "year", "years"),
    "eur": ("€", "eur", "euros", "euro"),
    "usd": ("$", "usd", "dollar", "dollars"),
    "percent": ("%", "percent", "per cent", "pour cent"),
}
ALIASES = {alias: unit for unit, names in UNITS.items() for alias in names}
UNIT = re.compile(
    r"[^\S\n]*("
    + "|".join(re.escape(a) for a in sorted(ALIASES, key=len, reverse=True))
    + r")(?!\w)",
    re.IGNORECASE,
)
BREAK = re.compile(r"[.!?;,](?:\s+|$)|\n+")


@dataclass(frozen=True)
class Amount:
    value: str
    unit: str | None
    start: int
    end: int


def amounts(text: str) -> Iterator[Amount]:
    for token in TOKENS.finditer(text):
        value = token["amount"]
        if value is not None:
            unit = UNIT.match(text, token.end())
            yield Amount(
                value.replace("−", "-"),
                ALIASES[unit[1].lower()] if unit else None,
                token.start(),
                unit.end() if unit else token.end(),
            )


def identifiers(text: str) -> set[str]:
    return {
        match[0].casefold()
        for match in TOKENS.finditer(text)
        if match["label"] is not None and any(char.isdigit() for char in match[0])
    }


def supported(
    claim: str, quote: str, body: str, *, references: tuple[str, ...] = ()
) -> bool:
    required = list(amounts(claim))
    labels = identifiers(claim) - set(references)
    if not required and not labels:
        return quote in body
    evidence = list(amounts(body))
    # Limit each quote occurrence to a single statement. A copied paragraph
    # must not join an identifier from one row with a value from the next.
    spans = [0, *(delimiter.end() for delimiter in BREAK.finditer(body)), len(body)]
    for index, (start, end) in enumerate(pairwise(spans)):
        local = identifiers(body[start:end])
        if labels and not local and index:
            # A short incident heading or a table row label can introduce
            # the following value, but never borrow from another filled row.
            heading = body[spans[index - 1] : start].strip()
            if len(heading) <= 96 and not any(amounts(heading)):
                local = identifiers(heading)
        if not labels <= local:
            continue
        for match in re.finditer(re.escape(quote), body):
            left = max(start, match.start())
            right = min(end, match.end())
            if left >= right:
                continue
            if all(
                any(
                    left <= entry.start
                    and entry.end <= right
                    and entry.value == value.value
                    and entry.unit == value.unit
                    for entry in evidence
                )
                for value in required
            ):
                return True
    return False
