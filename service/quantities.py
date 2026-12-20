"""Conservative numeric equivalents for checked arithmetic and joint answers."""

import re
from collections.abc import Iterator
from datetime import date

from service import evidence

MONTHS = {
    name: index
    for names in (
        "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
        "january february march april may june july august september october november december",
    )
    for index, name in enumerate(names.split(), 1)
}
DATE = re.compile(
    r"(?<![\w.+/-])(\d{1,2}) (" + "|".join(MONTHS) + r")(?: (\d{4}))?\b(?! \d)",
    re.IGNORECASE,
)


def elapsed_days(end: str, start: str, facts: list[str]) -> tuple[int, set[int]] | None:
    """Resolve whole dates, never an assembly of individual numbers."""
    dates = []
    sources = set()
    for raw in (end, start):
        bound = next(
            (
                (m, i)
                for i, t in enumerate(facts)
                for m in DATE.finditer(t)
                if m[0].casefold() == raw.casefold()
            ),
            None,
        )
        if not bound:
            return None
        match, index = bound
        dates.append(
            (
                int(match[1]),
                MONTHS[match[2].casefold()],
                int(match[3]) if match[3] else None,
            )
        )
        sources.add(index)
    (d, m, y), (first, month, year) = dates
    # Within one record, an omitted year is safe only for a forward
    # interval in the same month. Never infer a rollover or a leap day.
    if not (y and year) and (
        len(sources) != 1 or m != month or max(d, first) > 28 and m == 2
    ):
        return None
    try:
        days = (
            date(y or year or 2001, m, d) - date(year or y or 2001, month, first)
        ).days
    except ValueError:
        return None
    return (days, sources) if days > 0 else None


CLOCK = re.compile(
    r"(?<![\w:+-])([01]?\d|2[0-3])(?:[ \u00a0\u202f]?h[ \u00a0\u202f]?|:)([0-5]\d)(?![\w:]|\s*[ap]\.?m)",
    re.IGNORECASE,
)


WHOLE_HOUR = re.compile(
    r"(\b(?:à|dès|at)\s+)([01]?\d|2[0-3])\s*h\b(?!\s*\d)", re.IGNORECASE
)


def expand_hours(text: str) -> str:
    return WHOLE_HOUR.sub(lambda m: m[1] + m[2] + ":00", text)


def decimal_key(raw: str) -> str:
    value = "".join(raw.split())
    # A single separator followed by three digits can indicate thousands.
    if re.fullmatch(r"[+-]?\d+[.,]\d{1,2}", value):
        value = value.replace(",", ".").rstrip("0").rstrip(".")
    return value


# Match the entire expression, including unsupported scales, to avoid taking
# "five" from "twenty-five" or "two" from "two million".
def vocabulary() -> dict[str, int]:
    words: dict[str, int] = {}
    for units, tens in (
        (
            "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf",
            "vingt trente quarante cinquante soixante",
        ),
        (
            "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen",
            "twenty thirty forty fifty sixty seventy eighty ninety",
        ),
    ):
        names = units.split()
        for i, name in enumerate(names):
            words[name.replace("-", " ")] = i
        for n, tens_word in enumerate(tens.split(), 2):
            words[tens_word] = n * 10
            for i, name in enumerate(names[1:10], 1):
                join = " et " if name == "un" else " "
                words[tens_word + join + name] = n * 10 + i
        french = names[0] == "zéro"
        if french:
            for i, name in enumerate(names[1:], 1):
                suffix = name.replace("-", " ")
                if i >= 10:
                    words["soixante " + ("et " if i == 11 else "") + suffix] = 60 + i
                words["quatre vingt " + suffix] = 80 + i
        for n, name in enumerate(names[1:10], 1):
            if french and n == 1:
                continue
            words[name + (" cents" if french else " hundred")] = n * 100
            words[name + (" mille" if french else " thousand")] = n * 1000
    words.update({"une": 1, "cent": 100, "mille": 1000, "quatre vingts": 80})
    return words


WORDS = vocabulary()
SCALES = "million millions milliard milliards billion billions trillion trillions"
PARTS = {p for name in WORDS for p in name.split()} | set(SCALES.split())
PART = r"(?:" + "|".join(sorted(PARTS - {"et"})) + r")\b"
NUMBER = re.compile(
    r"(?<![\w-])" + PART + r"(?:[ -](?:et[ -])?" + PART + r")*(?![\w-])", re.IGNORECASE
)
UNSAFE = re.compile(r"(?:\b(?:moins|minus|point|virgule)|\d|[+−-])\s*$", re.IGNORECASE)


def digits(text: str) -> str:
    def translate(match: re.Match[str]) -> str:
        key = match[0].lower().replace("-", " ")
        if key in ("un", "une") and not evidence.UNIT.match(text, match.end()):
            return match[0]
        if UNSAFE.search(text, max(0, match.start() - 24), match.start()):
            return match[0]
        if key == "cent" and re.search(
            r"\b(?:pour|per)\s+$", text[: match.start()], re.IGNORECASE
        ):
            return match[0]
        if key in WORDS:
            return str(WORDS[key])
        # Exact thousands + hundreds, without accepting partial matches.
        for scale in (" mille ", " thousand "):
            left, sep, right = key.partition(scale)
            if sep:
                base = WORDS.get(left + scale.rstrip())
                rest = WORDS.get(right)
                if base and rest and rest < 1000:
                    return str(base + rest)
        return match[0]

    return NUMBER.sub(translate, text)


def amounts(text: str) -> Iterator[evidence.Amount]:
    # Clock parts cannot be reused as individual counts. Remove the whole
    # time before interpreting the remaining measurements.
    numeric = digits(CLOCK.sub(" ", expand_hours(text)))
    for a in evidence.amounts(numeric):
        if not a.unit and re.match(
            r"\s+(?:millions?|milliards?|billions?|trillions?)\b",
            numeric[a.end : a.end + 18],
            re.IGNORECASE,
        ):
            yield evidence.Amount(a.value, "conflict", a.start, a.end)
        else:
            yield a
