"""Conservative static visibility for HTML and XHTML. No cascade or resource loading."""

from collections.abc import Iterable
from dataclasses import dataclass

import tinycss2 as css
from tinycss2.ast import (
    Declaration,
    DimensionToken,
    HashToken,
    IdentToken,
    LiteralToken,
    Node,
    NumberToken,
    PercentageToken,
    QualifiedRule,
    WhitespaceToken,
)

type Names = frozenset[str]
type Selector = tuple[Names, ...]
CONCEALED = {
    "display": {"none"},
    "visibility": {"hidden", "collapse"},
    "content-visibility": {"hidden"},
    "mso-hide": {"all"},
    "color": {"transparent"},
    "-webkit-text-fill-color": {"transparent"},
}
NUMERIC = {"opacity", "font-size", "max-height", "max-width", "height", "width"}
UNSUPPORTED = {
    "clip",
    "clip-path",
    "filter",
    "transform",
    "-webkit-transform",
    "-webkit-clip-path",
    "position",
    "zoom",
    "rotate",
    "offset-path",
    "perspective",
    "scale",
    "mask",
    "mask-image",
    "-webkit-mask",
    "-webkit-mask-image",
    "text-indent",
    "translate",
    "animation",
    "animation-name",
    "font",
}


def hides(prop: Declaration) -> bool:
    key = prop.lower_name
    if (
        key not in CONCEALED
        and key not in NUMERIC
        and key not in UNSUPPORTED
        and key != "line-height"
    ):
        return False
    tokens = [v for v in prop.value if not isinstance(v, WhitespaceToken)]
    if len(tokens) != 1:
        raise ValueError("invalid_file")
    token = tokens[0]
    if isinstance(token, IdentToken):
        value = token.lower_value
        if key in UNSUPPORTED and value not in {
            "none",
            "initial",
            "auto",
            "unset",
            "static",
        }:
            raise ValueError("invalid_file")
        return value in CONCEALED.get(key, set())
    if key in {"color", "-webkit-text-fill-color"} and isinstance(token, HashToken):
        value = token.value
        if len(value) not in (3, 4, 6, 8):
            raise ValueError("invalid_file")
        return (len(value) == 4 and value.endswith("0")) or (
            len(value) == 8 and value.endswith("00")
        )
    if isinstance(token, (NumberToken, PercentageToken, DimensionToken)):
        number = token.value
        if not isinstance(number, (int, float)):
            raise TypeError("invalid_file")
        if key in {"line-height", "opacity", "font-size"}:
            # Very small values may round to fully transparent or zero-size
            # text. Font metrics and the compositor are outside this reader.
            cutoff = 2 if isinstance(token, PercentageToken) else 0.02
            if (key == "line-height" or number > 0) and number < cutoff:
                raise ValueError("invalid_file")
        if key in NUMERIC or key == "line-height":
            return number <= 0
        if key == "text-indent" and token.value == 0:
            return False
    # In particular don't treat unresolved CSS variables, masks, conditional
    # transforms or a dynamic alpha channel as reliable evidence.
    raise ValueError("invalid_file")


def hidden(properties: str | list[Node]) -> bool:
    result = False
    for prop in css.parse_blocks_contents(
        properties, skip_comments=True, skip_whitespace=True
    ):
        if not isinstance(prop, Declaration):
            raise TypeError("invalid_file")
        result |= hides(prop)
    return result


def selectors(nodes: list[Node]) -> Iterable[Selector]:
    parts: list[Names] = []
    names: set[str] = set()
    dot = False
    for token in nodes:
        if dot:
            if not isinstance(token, IdentToken):
                raise ValueError("invalid_file")
            names.add("." + token.value.lower())
            dot = False
        elif isinstance(token, LiteralToken) and token.value == ".":
            dot = True
        elif isinstance(token, HashToken) and token.is_identifier:
            names.add("#" + token.value.lower())
        elif isinstance(token, IdentToken) and not names:
            names.add(token.lower_value)
        elif isinstance(token, LiteralToken) and token.value == "*" and not names:
            names.add("*")
        elif isinstance(token, WhitespaceToken) or (
            isinstance(token, LiteralToken) and token.value == ","
        ):
            if names:
                parts.append(frozenset(names))
                names.clear()
            if isinstance(token, LiteralToken):
                if not parts:
                    raise ValueError("invalid_file")
                yield tuple(parts)
                parts.clear()
        else:
            raise ValueError("invalid_file")
    if names:
        parts.append(frozenset(names))
    if dot or not parts:
        raise ValueError("invalid_file")
    yield tuple(parts)


def matches(selector: Selector, path: tuple[Names, ...]) -> bool:
    if not selector[-1] <= path[-1]:
        return False
    index = len(path) - 2
    for part in reversed(selector[:-1]):
        while index >= 0 and not part <= path[index]:
            index -= 1
        if index < 0:
            return False
        index -= 1
    return True


def names(tag: str, props: dict[str, str]) -> Names:
    # Ignore case even on pages that don't require quirks mode. A false
    # positive omits a label rather than exposing a concealed instruction.
    return frozenset(
        {
            "*",
            tag,
            "#" + props.get("id", "").lower(),
            *("." + c.lower() for c in props.get("class", "").split()),
        }
    )


@dataclass
class Visibility:
    rules: list[Selector]
    left: int = 1_000_000

    @classmethod
    def load(cls, styles: list[str]) -> "Visibility":
        if sum(map(len, styles)) > 65_536 or len(styles) > 64:
            raise ValueError("parser_limit")
        rules: list[Selector] = []
        for sheet in styles:
            for rule in css.parse_stylesheet(
                sheet, skip_comments=True, skip_whitespace=True
            ):
                if not isinstance(rule, QualifiedRule):
                    raise TypeError("invalid_file")
                if hidden(rule.content):
                    for check in selectors(rule.prelude):
                        if len(rules) >= 256 or len(check) > 10:
                            raise ValueError("parser_limit")
                        rules.append(check)
        return cls(rules)

    def excluded(self, props: dict[str, str], path: tuple[Names, ...]) -> bool:
        if (
            "hidden" in props
            or "popover" in props
            or props.get("aria-hidden", "").strip().lower() == "true"
        ):
            return True
        self.left -= len(self.rules)
        if self.left < 0:
            raise ValueError("parser_limit")
        if "style" in props and hidden(props["style"]):
            return True
        return any(matches(rule, path) for rule in self.rules)
