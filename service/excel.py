"""Preserve common Excel units, calendar dates and leading zeroes in citations."""

import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext

BUILTIN = {
    9: "0%",
    10: "0.00%",
    14: "m/d/yy",
    15: "d-mmm-yy",
    16: "d-mmm",
    17: "mmm-yy",
    18: "h:mm AM/PM",
    19: "h:mm:ss AM/PM",
    20: "h:mm",
    21: "h:mm:ss",
    22: "m/d/yy h:mm",
    45: "mm:ss",
    46: "[h]:mm:ss",
    47: "mm:ss.0",
}
# Built-in date/time formats used by localized versions of Excel.
for index in (*range(27, 37), *range(50, 59)):
    BUILTIN[index] = "h:mm:ss" if index in (32, 33) else "yyyy-mm-dd"


def sections(code: str) -> list[str]:
    if len(code) > 512:
        raise ValueError("parser_limit")
    return re.split(r'(?<!\\);(?=(?:[^"]*"[^"]*")*[^"]*$)', code)


def visible_text(value: str, code: str) -> str:
    parts = sections(code)
    return "" if len(parts) == 4 and not parts[3].strip() else value


def calendar(number: Decimal, style: str, mac: bool) -> str:
    if not 0 <= number < 3000000:
        raise ValueError("invalid_file")
    total = int((number * 86400).to_integral_value(rounding=ROUND_HALF_UP))
    days, seconds = divmod(total, 86400)
    hours, tail = divmod(seconds, 3600)
    minutes, second = divmod(tail, 60)
    if "[h]" in style:
        hours += 24 * days
    clock = f"{hours:02}:{minutes:02}"
    if second or "s" in style:
        clock += f":{second:02}"
    if not re.search("[yd]", style):
        return clock
    # Serial 60 denotes the nonexistent leap day in Excel's 1900 system.
    if not mac and days == 60:
        raise ValueError("invalid_file")
    start = date(1904, 1, 1) if mac else date(1899, 12, 31)
    day = start + timedelta(days=days - int(not mac and days > 60))
    return day.isoformat() + (" " + clock if "h" in style or "s" in style else "")


def suffix(code: str, currency: str | None) -> str | None:
    # Preserve a short visible unit, never arbitrary text or a sample value
    # embedded in a format. Ignore units in unselected format sections.
    literals = " ".join(re.findall(r'"([^"]*)"', code))
    literal = " ".join(literals.split())
    if currency:
        tax = re.fullmatch(
            r"(?:[$€£¥]|EUR|USD|GBP|JPY)?\s*(HT|TTC|HTVA|TVAC|(?:incl|excl)\.? VAT)",
            literal,
            re.IGNORECASE,
        )
        return currency + (" " + tax[1] if tax else "")
    if re.fullmatch(
        r"kg|g|mg|t|km|cm|mm|m²?|m³|ml|L|l|kW|kWh|MWh|°C|h|min|s|ms|jours?|days?",
        literal,
    ):
        return literal
    return None


def formatted(raw: str, code: str, mac: bool) -> str:
    if raw == "":
        return ""
    if len(raw) > 96 or not re.fullmatch(
        r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", raw
    ):
        raise ValueError("invalid_file")
    amount = Decimal(raw)
    if abs(amount.adjusted()) > 320:
        raise ValueError("invalid_file")
    parts = sections(code)
    selected = (
        2
        if not amount and len(parts) >= 3
        else 1
        if amount < 0 and len(parts) >= 2
        else 0
    )
    code = parts[selected].strip()
    if not code and len(parts) > 1:
        return ""
    if not code or code.lower() == "general":
        return raw
    # Omit decorations, colors, language tags and quoted literals before
    # interpreting control characters, notably escaped percentage signs.
    style = re.sub(r'"[^"]*"|\\.|_.|\*.|\[(?![hH]\])[^\]]+\]', "", code).lower()
    if re.search(r"[ydhs]", style) and "0" not in style.split(".")[0]:
        return calendar(amount, style, mac)
    currency = re.search(
        r"[$€£¥]|\b(?:EUR|USD|GBP|JPY)\b",
        re.sub(r"\[\$([^-]*)(?:-[^\]]*)?\]", r"\1", code),
        re.IGNORECASE,
    )
    unit = (
        "%" if "%" in style else suffix(code, currency[0].upper() if currency else None)
    )
    pattern = re.search(r"[#0,]+(?:\.([#0]+))?", style)
    if not pattern:
        return raw
    if not unit:
        if re.fullmatch(r"0{2,32}", style) and amount == int(amount):
            return ("-" if amount < 0 else "") + str(abs(int(amount))).zfill(len(style))
        return raw
    places = pattern[1] or ""
    if len(places) > 16 or abs(amount.adjusted()) > 50:
        raise ValueError("invalid_file")
    with localcontext() as context:
        context.prec = 72
        scaled = amount * 100 if unit == "%" else amount
        result = format(
            scaled.quantize(Decimal(1).scaleb(-len(places)), rounding=ROUND_HALF_UP),
            "f",
        )
    if "#" in places:
        whole, _, fraction = result.partition(".")
        fraction = fraction.rstrip("0").ljust(places.count("0"), "0")
        result = whole + ("." + fraction if fraction else "")
    return f"{result} {unit}"
