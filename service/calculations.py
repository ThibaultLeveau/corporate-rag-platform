"""Small, server-computed deductions from cited quantities. No expression evaluator."""

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from pydantic import Field

from service import evidence, quantities
from service import schemas as s
from service.quantities import CLOCK

INSTRUCTIONS = """For a requested calculation, report the input facts separately. NEVER put a
computed number in a direct claim or quote. Instead add optional top-level "calculation" like
{"left":"17","operation":"percent","right":"320"} for 17 as a percentage of 320. Allowed
operations: add, subtract (left minus right), multiply, divide, percent (100 times left divided
by right). Copy operands with exact signs, units and number formatting from the verified claims
or a given in the question. For counts omit nouns like boxes or tickets. Preserve measurement,
currency and time units. For a percentage of a quantity, multiply the quantity by the exact
percentage including the % sign. For elapsed minutes use subtract with two complete times (e.g. 15 h 15
minus 14 h 30). For a clock time use add or subtract with a time and a duration in hours or
minutes. Use 24-hour times as given. Use only one supported operation, otherwise omit calculation."""


class Calculation(s.Payload):
    left: str = Field(min_length=1, max_length=40)
    operation: Literal[
        "add",
        "subtract",
        "multiply",
        "divide",
        "percent",
        "rate",
        "convert",
        "elapsed",
        "reduce_below",
    ]
    right: str = Field(min_length=1, max_length=40)


def operand(raw: str, facts: list[str]) -> tuple[Decimal, str | None, str, int] | None:
    amounts = list(evidence.amounts(raw))
    if len(amounts) != 1:
        return None
    a = amounts[0]
    # Some models include the counted noun despite the compact operand
    # format. Bind it literally to its quantity before dropping the noun.
    noun = raw[a.end :]
    counted = not a.unit and re.fullmatch(r" [^\W\d_]{2,24}", noun) is not None
    if (
        a.start
        or (a.end != len(raw) and not counted)
        or a.unit == "conflict"
        or not raw.startswith(a.value)
        or re.fullmatch(r"[+-]?[1-9]\d{0,2}[.,]\d{3}", a.value)
        or not re.fullmatch(
            r"[+-]?(?:\d{1,12}|\d{1,3}(?:[ \u00a0\u202f]\d{3}){1,3})(?:[.,]\d{1,6})?",
            a.value,
        )
    ):
        return None
    for i, fact in enumerate(facts):
        if counted and not any(
            v.value == a.value
            and v.unit is None
            and fact[v.start : v.end + len(noun)].casefold() == raw.casefold()
            and re.match(r"(?!\w)", fact[v.end + len(noun) :])
            for v in evidence.amounts(fact)
        ):
            continue
        if any(
            v.unit == a.unit
            and quantities.decimal_key(v.value) == quantities.decimal_key(a.value)
            for v in quantities.amounts(fact)
        ):
            number = Decimal("".join(a.value.split()).replace(",", "."))
            return number, a.unit, "" if counted else raw[len(a.value) :], i
    return None


HOUR = re.compile(r"([01]?\d|2[0-3])\s*h", re.IGNORECASE)


def exact_hour(raw: str, facts: list[str]) -> tuple[int, int] | None:
    if match := HOUR.fullmatch(raw):
        # A duration such as "pendant 12 h" is not a time of day.
        time = re.compile(
            r"\b(?:à|vers|dès|at)\s+0?" + str(int(match[1])) + r"\s*h\b(?!\s*\d)",
            re.IGNORECASE,
        )
        for i, fact in enumerate(facts):
            if time.search(fact):
                return int(match[1]) * 60, i
    return None


def clock(raw: str, facts: list[str]) -> tuple[int, int] | None:
    target = CLOCK.fullmatch(raw)
    if not target:
        return exact_hour(raw, facts)
    for i, fact in enumerate(facts):
        for match in CLOCK.finditer(quantities.expand_hours(fact)):
            if (int(target[1]), target[2]) == (int(match[1]), match[2]):
                return int(match[1]) * 60 + int(match[2]), i
    return None


@dataclass(frozen=True)
class Result:
    value: str
    equation: str
    percentage: Decimal | None = None


def time_result(
    request: Calculation, facts: list[str], claims: list[tuple[str, int]], lang: str
) -> Result | None:
    left = clock(request.left, facts)
    if not left or request.operation not in ("add", "subtract"):
        return None
    start, i = left
    sign = "+" if request.operation == "add" else "−"
    if right := clock(request.right, facts):
        before, j = right
        if request.operation != "subtract" or before > start:
            return None
        delta = start - before
        result = f"{delta} minute" + ("s" if delta != 1 else "")
    else:
        duration = operand(request.right, facts)
        if not duration:
            return None
        count, unit, _, j = duration
        if unit not in ("minutes", "hours") or count < 0 or int(count) != count:
            return None
        minutes = int(count) * (60 if unit == "hours" else 1)
        end = start + minutes if sign == "+" else start - minutes
        # The date and time zone of a midnight rollover are not established.
        if not 0 <= end < 24 * 60:
            return None
        hours, minute = divmod(end, 60)
        result = f"{hours} h {minute:02}" if lang == "fr" else f"{hours:02}:{minute:02}"
    sources = sorted({claims[k][1] for k in (i, j) if k < len(claims)})
    if not sources:
        return None
    markers = " ".join(f"[{n}]" for n in sources)
    return Result(result, f"{request.left} {sign} {request.right} = {result} {markers}")


DURATIONS = {
    "hours": (3600, "heures"),
    "minutes": (60, "minutes"),
    "seconds": (1, "secondes"),
    "years": (12, "ans"),
    "months": (1, "mois"),
}


def convert(
    number: Decimal, unit: str, step: Calculation, lang: str, source: int
) -> Result | None:
    target = step.right
    if unit not in DURATIONS or target not in DURATIONS or number < 0:
        return None
    # Calendar months do not have a fixed number of days.
    calendar = {"years", "months"}
    if (unit in calendar) != (target in calendar) or unit == target:
        return None
    result = number * DURATIONS[unit][0] / DURATIONS[target][0]
    if result != result.to_integral_value():
        return None
    display = DURATIONS[target][1] if lang == "fr" else target
    if result == 1 and display != "mois":
        display = display.removesuffix("s")
    value = f"{int(result)} {display}"
    return Result(value, f"{step.left} = {value} [{source}]")


RATE = re.compile(
    r"(?P<noun>[^\S\n\r]+[^\W\d_]+)?[^\S\n\r]*(?:/[^\S\n\r]*|\b(?:par|per)[^\S\n\r]+)"
    r"(?P<period>minutes?|min|heures?|hours?|h|jours?|days?)\b",
    re.IGNORECASE,
)


def rate_source(raw: str, unit: str, facts: list[str]) -> int | None:
    # Only an explicit count per unit can cancel the duration. Never
    # infer that a nearby quantity on the same line denotes a rate.
    amount = next(evidence.amounts(raw))
    noun = raw[amount.end :].casefold()
    for i, fact in enumerate(facts):
        for a in evidence.amounts(fact):
            if a.unit or fact[a.start : a.end] != amount.value:
                continue
            match = RATE.match(fact, a.end)
            if (
                match
                and (not noun or noun == (match["noun"] or "").casefold())
                and evidence.ALIASES[match["period"].casefold()] == unit
            ):
                return i
    return None


def compute(
    calculation: Calculation | None,
    claims: list[tuple[str, int]],
    question: str,
    lang: str,
) -> Result | None:
    if calculation is None:
        return None
    facts = [claim for claim, _ in claims] + [question]
    if calculation.operation == "elapsed":
        elapsed = quantities.elapsed_days(calculation.left, calculation.right, facts)
        if not elapsed:
            return None
        days, sources = elapsed
        markers = " ".join(
            f"[{n}]" for n in sorted({claims[i][1] for i in sources if i < len(claims)})
        )
        if not markers:
            return None
        value_in_days = (
            f"{days} "
            + ("jour" if lang == "fr" else "day")
            + ("s" if days != 1 else "")
        )
        return Result(
            value_in_days,
            f"{calculation.left} − {calculation.right} = {value_in_days} {markers}",
        )
    if CLOCK.fullmatch(calculation.left) or (
        HOUR.fullmatch(calculation.left)
        and exact_hour(calculation.left, facts) is not None
    ):
        return time_result(calculation, facts, claims, lang)
    left = operand(calculation.left, facts)
    if calculation.operation == "convert":
        if not left:
            return None
        quantity, unit, _, source = left
        if source >= len(claims) or not unit:
            return None
        return convert(quantity, unit, calculation, lang, claims[source][1])
    right = operand(calculation.right, facts)
    if not left or not right:
        return None
    x, u, suffix, i = left
    y, v, other, j = right
    if calculation.operation == "reduce_below":
        # A strict count limit requires one fewer item than the boundary.
        # Its sign and quantity must come from the same cited expression.
        if (
            u
            or v
            or not (
                x >= y > 0
                and calculation.left.isdecimal()
                and calculation.right.isdecimal()
            )
        ):
            return None
        threshold = next(
            (
                k
                for k, (fact, _) in enumerate(claims)
                for a in evidence.amounts(fact)
                if not a.unit
                and a.value == calculation.right
                and re.search(r"(?<![=<>])<[ \u00a0\u202f]*$", fact[: a.start])
            ),
            None,
        )
        if threshold is None:
            return None
        markers = " ".join(
            f"[{n}]"
            for n in sorted({claims[k][1] for k in (i, threshold) if k < len(claims)})
        )
        minimum = str(int(x - y + 1))
        return Result(minimum, f"{x} − ({y} − 1) = {minimum} {markers}")
    if calculation.operation == "rate":
        if u or not v or x < 0 or y < 0:
            return None
        index = rate_source(calculation.left, v, facts)
        if index is None:
            return None
        i = index
    if (
        x == y
        and u == v
        and i == j
        and i < len(claims)
        and calculation.operation in ("add", "subtract", "percent", "divide")
    ):
        # Both lookups bind the first occurrence. Require a second cited
        # measurement for a zero difference, a unit ratio or a repeated addend.
        for other_index, (fact, citation) in enumerate(claims):
            if (
                citation != claims[i][1]
                and " ".join(fact.casefold().split())
                != " ".join(facts[i].casefold().split())
                and operand(calculation.right, [fact])
            ):
                j = other_index
                break
    citations = sorted({claims[k][1] for k in (i, j) if k < len(claims)})
    if not citations or (x == y and u == v and i == j):
        return None
    op = calculation.operation
    if op in ("add", "subtract", "percent") and u != v:
        return None
    if op == "add":
        sign, value = "+", x + y
    elif op == "subtract":
        sign, value = "−", x - y
        if u == "percent":
            suffix = " points de pourcentage" if lang == "fr" else " percentage points"
    elif op == "rate":
        sign, value = "×", x * y
    elif op == "multiply":
        if u == "percent" and v != "percent":
            value, suffix = x * y / 100, other
        elif v == "percent" and u != "percent":
            value = x * y / 100
        elif u and v:
            return None
        else:
            value, suffix = x * y, suffix or other
        sign = "×"
    else:
        if not y:
            return None
        if v and u != v:
            if (
                op != "divide"
                or u not in ("hours", "minutes", "seconds")
                or v not in ("hours", "minutes", "seconds")
            ):
                return None
            x *= DURATIONS[u][0]
            y *= DURATIONS[v][0]
            suffix = ""
        sign, value = "÷", x / y
        if u == v:
            suffix = ""
        if op == "percent":
            value *= 100
            suffix = " %"
    number = f"{value:.2f}".rstrip("0").rstrip(".")
    relation = "=" if Decimal(number) == value else "≈"
    if lang == "fr":
        number = number.replace(".", ",")
    scale = " × 100" if op == "percent" else ""
    markers = " ".join(f"[{n}]" for n in citations)
    return Result(
        number + suffix,
        f"{calculation.left} {sign} {calculation.right}{scale} {relation} {number}{suffix} {markers}",
        value if op == "percent" else None,
    )


def render(
    calculation: Calculation | None,
    claims: list[tuple[str, int]],
    question: str,
    lang: str,
) -> str:
    result = compute(calculation, claims, question, lang)
    return result.equation if result else ""
