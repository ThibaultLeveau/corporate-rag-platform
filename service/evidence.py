"""Check identifiers and quantities in a provider's verbatim citation."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

from service.blocks import Cell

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
    "milliseconds": (
        "ms",
        "millisecond",
        "milliseconds",
        "milliseconde",
        "millisecondes",
    ),
    "kg": ("kg", "kilogram", "kilograms", "kilogramme", "kilogrammes"),
    "g": ("g", "gram", "grams", "gramme", "grammes"),
    "mg": ("mg", "milligram", "milligrams", "milligramme", "milligrammes"),
    "km": (
        "km",
        "kilometre",
        "kilometres",
        "kilometer",
        "kilometers",
        "kilomètre",
        "kilomètres",
    ),
    "m": ("m", "metre", "metres", "meter", "meters", "mètre", "mètres"),
    "m²": ("m²", "square metres", "square meters", "mètre carré", "mètres carrés"),
    "m³": ("m³", "cubic metres", "cubic meters", "mètre cube", "mètres cubes"),
    "cm": (
        "cm",
        "centimetre",
        "centimetres",
        "centimeter",
        "centimeters",
        "centimètre",
        "centimètres",
    ),
    "mm": (
        "mm",
        "millimetre",
        "millimetres",
        "millimeter",
        "millimeters",
        "millimètre",
        "millimètres",
    ),
    "l": ("l", "litre", "litres", "liter", "liters"),
    "ml": ("ml", "millilitre", "millilitres", "milliliter", "milliliters"),
    "kw": ("kw", "kilowatt", "kilowatts"),
    "kwh": (
        "kwh",
        "kilowatt-hour",
        "kilowatt-hours",
        "kilowattheure",
        "kilowattheures",
    ),
    "celsius": ("°c", "° c"),
    "fahrenheit": ("°f", "° f"),
    # A bare dollar or yen/yuan sign cannot establish an ISO currency.
    "dollar": ("$", "dollar", "dollars"),
    "¥": ("¥",),
    "gbp": ("£", "gbp"),
    "usd": ("usd",),
    "cad": ("cad",),
    "aud": ("aud",),
    "chf": ("chf",),
    "jpy": ("jpy",),
    "cny": ("cny",),
    "percent": ("%", "percent", "per cent", "pour cent"),
    "percentage_points": (
        "percentage point",
        "percentage points",
        "point de pourcentage",
        "points de pourcentage",
    ),
}
ALIASES = {alias: unit for unit, names in UNITS.items() for alias in names}
CURRENCY_BEFORE = re.compile(
    r"([+\-−]?)([€£$¥]|(?<!\w)(?:eur|usd|gbp|cad|aud|chf|jpy|cny))[^\S\n]*\Z",
    re.IGNORECASE,
)
UNIT = re.compile(
    r"[^\S\n]*("
    + "|".join(re.escape(a) for a in sorted(ALIASES, key=len, reverse=True))
    + r")(?!\w)",
    re.IGNORECASE,
)
# Keep coordinated labels and their numbers in separate entries, even in a
# flattened table. Preserve decimal commas, hyphenated codes and prose like
# "P1: diagnostic et prise en charge sous 15 minutes".
BREAK = re.compile(
    r"[.!?;,](?:\s+|$)|[,;](?=[^\W\d_])|[\n\t|•→]+|[ \u00a0]+[/–—-][ \u00a0]+"
)
JOIN = re.compile(
    r"\s+(?:and|or|but|then|while|whereas|et|ou|mais|puis|contre|alors que|versus|vs\.?)\s+",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Amount:
    value: str
    unit: str | None
    start: int
    end: int


def amounts(text: str) -> Iterator[Amount]:
    previous_end = 0
    for token in TOKENS.finditer(text):
        value = token["amount"]
        if value is None:
            continue
        start, end = token.span()
        # A suffix on the preceding amount must not also prefix this one.
        prefix = CURRENCY_BEFORE.search(text, previous_end, start)
        suffix = UNIT.match(text, end)
        unit = ALIASES.get(suffix[1].lower(), "conflict") if suffix else None
        if suffix:
            end = suffix.end()
        if prefix:
            start = prefix.start()
            currency = ALIASES.get(prefix[2].lower(), "conflict")
            if (unit and currency != unit) or (prefix[1] and value[0] in "+-−"):
                unit = "conflict"
            else:
                unit = currency
            value = prefix[1] + value
        previous_end = end
        yield Amount(value.replace("−", "-"), unit, start, end)


# Mirror the alphabetic symbol form stored by technical_ids. A suffix
# such as _AUX is part of the name even if the request omitted it.
SYMBOL = re.compile(r"[a-z]+(?:_[a-z]+)+", re.ASCII | re.IGNORECASE)


def symbol(value: str) -> bool:
    return len(value) >= 4 and SYMBOL.fullmatch(value) is not None


def identifiers(text: str) -> set[str]:
    return {
        match[0].casefold()
        for match in TOKENS.finditer(text)
        if match["label"] is not None
        and match[0].casefold() not in ALIASES
        and (symbol(match[0]) or any(char.isdigit() for char in match[0]))
    }


def family(label: str) -> str:
    if symbol(label):
        # A value on another symbol's line cannot support this one.
        return "_"
    return re.sub(r"\d+", "#", label)


def ambiguous(labels: set[str]) -> bool:
    return len({family(label) for label in labels}) != len(labels)


def entries(body: str, *, text_rows: bool = False) -> Iterator[tuple[int, int]]:
    boundaries = [
        0,
        *(delimiter.end() for delimiter in BREAK.finditer(body)),
        len(body),
    ]
    for start, end in pairwise(boundaries):
        for join in JOIN.finditer(body, start, end):
            left, right = body[start : join.start()], body[join.end() : end]
            if (
                identifiers(left)
                and identifiers(right)
                and (text_rows or (any(amounts(left)) and any(amounts(right))))
            ):
                yield start, join.start()
                start = join.end()
        # A PDF may discard even the column separators between "P1: 15 min"
        # and "P2: 30 min". Require an explicit label before splitting there.
        for token in TOKENS.finditer(body, start, end):
            if not token["label"] or not (
                symbol(token[0]) or any(c.isdigit() for c in token[0])
            ):
                continue
            if body[token.end() : end].lstrip().startswith((":", "=")):
                before = body[start : token.start()]
                if identifiers(before) and (text_rows or any(amounts(before))):
                    yield start, token.start()
                    start = token.start()
        yield start, end


def required_labels(
    claim: str, question: str | None, present: set[str], references: tuple[str, ...]
) -> set[str] | None:
    # A title or section can supply a reference absent from the passage. When
    # the code occurs in the body it must agree with the cited entry itself.
    labels = identifiers(claim) - (set(references) - present)
    # A provider may omit "P1" from "It takes 15 minutes". Preserve the
    # requested subject even then. Comparisons need one claim per label.
    if question is None:
        return labels
    requested = identifiers(question)
    for key in {family(label) for label in requested}:
        peers = {label for label in present if family(label) == key}
        if not peers:
            continue
        wanted = peers & requested
        stated = peers & labels
        if not wanted or stated - wanted or (len(wanted) > 1 and not stated):
            return None
        # A compact code in the body still needs its own row, even when
        # the same label is a verified search match.
        if (
            len(peers) > 1
            or not wanted.issubset(references)
            or any(len(code) < 4 or symbol(code) for code in wanted)
        ):
            labels.update(stated or wanted)
    if not labels and ambiguous(present):
        return None
    return labels


TYPOGRAPHY = str.maketrans({"\u00a0": " ", "\u202f": " ", "’": "'"})


def original_quote(body: str, quote: str) -> str:
    """Restore a unique source substring after typographic substitutions only."""
    if quote in body:
        return quote
    # One code point for one code point. Never join lines, remove a
    # separator, change case or guess between similar entries.
    needle = quote.translate(TYPOGRAPHY)
    normalized = body.translate(TYPOGRAPHY)
    start = normalized.find(needle)
    if start < 0 or normalized.find(needle, start + 1) >= 0:
        return ""
    return body[start : start + len(quote)]


def source_text(body: str, text: str, quote: str) -> tuple[str, str]:
    original = original_quote(body, quote.strip())
    return (original if text.strip() == quote.strip() else text.strip(), original)


COMPARATIVE_JOIN = re.compile(
    r", (?:contre|par rapport [àa]|compared (?:to|with)|versus|against) ", re.IGNORECASE
)


def verbatim_comparison(quote: str, body: str, required: list[Amount]) -> bool:
    # Commas usually separate unrelated entries. Only keep both sides of
    # a *whole copied sentence* with a single, explicit comparison. Never
    # make the second value available to a paraphrase of the first side.
    if (
        len(required) != 2
        or not required[0].unit
        or required[0].unit != required[1].unit
        or not quote.endswith((".", "!", "?"))
        or re.search(r"[.!?](?:\s|$)|[;|\n\t]", quote[:-1])
    ):
        return False
    join = COMPARATIVE_JOIN.search(quote)
    if not join or not (required[0].end <= join.start() < required[1].start):
        return False
    start = body.index(quote)
    return (
        not body[:start].strip() or body[:start].rstrip().endswith((".", "!", "?"))
    ) and (start + len(quote) == len(body) or body[start + len(quote)].isspace())


def supported(
    claim: str,
    quote: str,
    body: str,
    *,
    references: tuple[str, ...] = (),
    question: str = "",
    cell: Cell | None = None,
) -> bool:
    if not quote or quote not in body:
        return False
    required = list(amounts(claim))
    if any(item.unit == "conflict" for item in required):
        return False
    present = identifiers(body)
    # A passage match does not bind a status to the right row. A single
    # requested code in the body must also disambiguate sibling entries.
    # A title-only match does not impose a new constraint on source text.
    target = references[0] if len(references) == 1 else None
    if (
        not target
        or target not in present
        or not any(family(label) == family(target) for label in present - {target})
    ):
        target = None
    labels = required_labels(
        claim, question if required else target, present, references
    )
    if labels is None:
        return False
    if target:
        labels.add(target)
    if not required and not labels:
        return True
    evidence = list(amounts(body))
    quotes = list(re.finditer(re.escape(quote), body))
    # A parsed cell has a trusted row/value boundary. The flattened text
    # also includes numeric table and row coordinates before the newline.
    # Only numbers in the value may be attributed to this row.
    if cell and required and body.endswith("\n" + cell.value):
        row = identifiers(cell.label or "") | identifiers(cell.heading or "")
        # A document code in the server-resolved heading can qualify a row
        # but cannot replace a different row identifier in the same family.
        header = identifiers(body.removesuffix(cell.value)) & set(references)
        if labels <= row | header and not ambiguous(row | header):
            boundary = len(body) - len(cell.value)
            return any(
                all(
                    any(
                        item.start >= max(boundary, match.start())
                        and item.end <= match.end()
                        and (item.value, item.unit) == (amount.value, amount.unit)
                        for item in evidence
                    )
                    for amount in required
                )
                for match in quotes
            )
        return False
    if (
        not cell
        and claim == quote
        and len(labels) == 1
        and labels == identifiers(quote)
        and verbatim_comparison(quote, body, required)
    ):
        return True
    text_rows = bool(target and not required)
    heading: set[str] = set()
    for start, end in entries(body, text_rows=text_rows):
        entry = body[start:end].strip()
        if not entry:
            continue
        direct = identifiers(entry)
        local = direct or heading
        # A requested symbol heading may qualify a row such as "P1: 15 min".
        # Never bind it to a row naming a different symbol.
        if (
            direct
            and len(heading) == 1
            and heading <= labels
            and all(symbol(key) and key in references for key in heading)
            and not any(symbol(key) for key in direct)
        ):
            local = direct | heading
        # Only the immediately preceding short, value-free heading may
        # supply a missing row label. Two competing labels are ambiguous.
        heading = direct if len(entry) <= 96 and not any(amounts(entry)) else set()
        if not labels <= local or ((required or text_rows) and ambiguous(local)):
            continue
        for match in quotes:
            left = max(start, match.start())
            right = min(end, match.end())
            if left >= right:
                continue
            if text_rows:
                # With competing codes, a correct quote alone cannot
                # establish a status copied from the neighbouring row.
                phrase = claim.strip().rstrip(".!?")
                if not phrase or not re.search(
                    rf"(?<!\w){re.escape(phrase)}(?!\w)",
                    body[left:right],
                    re.IGNORECASE,
                ):
                    continue
            if all(
                any(
                    left <= item.start
                    and item.end <= right
                    and item.value == value.value
                    and item.unit == value.unit
                    for item in evidence
                )
                for value in required
            ):
                return True
    return False


def cell_fact(cell: Cell, fact: str, body: str) -> str:
    """Identify a verbatim cell value without treating coordinates as quantities."""
    if (
        not cell.value
        or fact != cell.value.strip()
        or not body.endswith("\n" + cell.value)
    ):
        return fact
    labels = [
        v
        for v in (cell.label, cell.heading)
        if v and v in body.removesuffix(cell.value)
    ]
    if not labels or any(
        re.search(r"[\[\]<>\r\n\x00]|https?://", v, re.IGNORECASE) for v in labels
    ):
        return fact
    return " · ".join([*labels, fact])
