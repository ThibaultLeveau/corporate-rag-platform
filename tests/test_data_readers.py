"""Reader-specific grammar, resource limits and a shared address contract."""

import pytest

from service.blocks import Section
from service.extract import parse


@pytest.mark.parametrize(
    ("fmt", "payload"),
    [
        ("json", '{"a/b~": [1,{"π":"Value"}]}'),
        ("yaml", '"a/b~": [1, {"π": Value}]'),
        ("toml", '"a/b~" = [1, {"π" = "Value"}]'),
    ],
)
def test_escape_paths(fmt: str, payload: str) -> None:
    chunks = parse(fmt, payload.encode())
    assert len(chunks) == 2
    assert [c.model_dump()["location"]["data"]["pointer"] for c in chunks] == [
        "/a~1b~0/0",
        "/a~1b~0/1/π",
    ]
    assert chunks[-1].body == 'π = "Value"'


@pytest.mark.parametrize(
    ("fmt", "source"),
    [
        ("json", '{"bad":1, "bad":2}'),
        ("json", '{"x":"1","\\u0078":2}'),
        ("json", '{"x": true,}'),
        ("json", "[] []"),
        ("json", '"\\uddaa"'),
        ("json", '{"a":NaN}'),
        ("json", '{"a":-Infinity}'),
        ("json", '{"bad":[]..}'),
        ("jsonl", '{"id":1}\n\n{"id":2}'),
        ("jsonl", '{"id":1}\n{"id":2, "id":3}'),
        ("jsonl", '{"name":\n"Atlas"}'),
        ("yaml", "---\na: 1\na: 2"),
        ("yaml", "a: &x [1]\nb: *x"),
        ("yaml", "a: {<<: {stale: true}}"),
        ("yml", "a: !include private.txt"),
        ("yaml", "a: !!python/object/new:object []"),
        ("yaml", "a: [b,"),
        ("yaml", "? [a, b]\n: value"),
        ("yaml", "%YAML 1.1\n---\nstatus: on"),
        ("toml", '[a]\nb = "x"\nb = "y"'),
        ("toml", "x = inf"),
        ("ini", "[DEFAULT]\nkey = masked\n[a]\nvalue = 1"),
        ("ini", "[x]\nb = 1\nB = 2"),
        ("ini", "[a] garbage\nvalue = 1"),
    ],
)
def test_invalid_or_ambiguous_source(fmt: str, source: str) -> None:
    with pytest.raises(ValueError, match="invalid_file"):
        parse(fmt, source.encode())


@pytest.mark.parametrize(
    ("fmt", "source"),
    [
        ("json", "[" * 12 + "1" + "]" * 12),
        ("yaml", "a: " + "[" * 12 + "1" + "]" * 12),
        ("toml", "x = " + "[" * 12 + "1" + "]" * 12),
        ("jsonl", "{}\n" * 1201),
        ("ini", "[a]\nkey=" + "x" * 17000),
    ],
)
def test_input_limits(fmt: str, source: str) -> None:
    with pytest.raises(ValueError, match="parser_limit"):
        parse(fmt, source.encode())


def test_number_spelling_lines_and_root() -> None:
    chunks = parse(
        "json",
        b' \r\n{\r\n "price":\r\n  1.2300000000000000001e+15,\r\n "active":false,"when":null,"empty":""}',
    )
    assert [c.body for c in chunks] == [
        "price = 1.2300000000000000001e+15",
        "active = false",
        "when = null",
        'empty = ""',
    ]
    loc = chunks[0].model_dump()["location"]
    assert loc["lines"] == {"kind": "lines", "start": 3, "end": 4}
    scalar = parse("jsonl", b'false\r\nnull\r\n"ok"\n')
    assert [c.body for c in scalar] == ["false", "null", '"ok"']
    assert scalar[-1].model_dump()["location"]["data"] == {"pointer": "", "record": 3}


def test_repeated_record_and_literal_multiline() -> None:
    data = b"---\nnote: |-\n  # data\n  value\n# MASKED\n---\nnote: no\n"
    chunks = parse("yaml", data)
    assert [c.body for c in chunks] == ['note = "# data\\nvalue"', 'note = "no"']
    first, second = [c.model_dump()["location"] for c in chunks]
    assert first["data"] == {"pointer": "/note", "record": 1}
    assert first["lines"] == {"kind": "lines", "start": 2, "end": 4}
    assert second["data"] == {"pointer": "/note", "record": 2}
    assert second["lines"]["start"] == 7


def test_local_settings_without_interpolation() -> None:
    items = parse("ini", b"[a]\nlink = %(secret)s ; MASKED\nid = 0012\n")
    assert [c.body for c in items] == ['link = "%(secret)s"', 'id = "0012"']
    docs = parse(
        "toml", b'[[a]]\ntags = [\n "x#0", # MASKED\n "y"]\n[[a]]\nvalue = 2026-03-04\n'
    )
    assert len(docs) == 3 and "MASKED" not in str(docs)
    assert [c.model_dump()["location"]["data"]["pointer"] for c in docs] == [
        "/a/0/tags/0",
        "/a/0/tags/1",
        "/a/1/value",
    ]
    assert "2026-03-04" in docs[2].body


def test_compact_json_preserves_offsets_and_anchors() -> None:
    chunks = parse("json", b'{"a":{"note":"' + b"word " * 5000 + b'","id":"B"}}')
    assert len(chunks) > 40
    assert all(
        c.model_dump()["location"]["data"]["pointer"] == "/a/note" for c in chunks[:-1]
    )
    assert chunks[-1].body == 'id = "B"'
    assert chunks[1].fragment and chunks[1].fragment.start > 0


def test_broken_data_anchor() -> None:
    valid = parse("json", b'{"a":{"key":1}}')[0].model_dump()["location"]
    assert Section.model_validate(valid)
    for update in (
        {"data": {"pointer": "/b/key"}},
        {"data": {"pointer": "/a/a~x"}},
        {"lines": None},
        {"chapter": 1},
        {"heading": 1},
    ):
        with pytest.raises(ValueError):
            Section.model_validate(valid | update)
