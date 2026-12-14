from pathlib import Path

import pytest

from tests.python_groups import Inventory, record, require_complete


@pytest.mark.parametrize(
    ("expected", "actual"),
    [
        ([], []),
        (["a", "a"], ["a", "a"]),
        (["a", "b"], ["b"]),
        (["a", "b"], ["a", "a"]),
        (["a", "b"], ["a", "b", "b"]),
        (["a", "b"], ["b", "c"]),
    ],
)
def test_incomplete_or_duplicate_inventory_stops_validation(
    expected: list[str], actual: list[str]
) -> None:
    with pytest.raises(pytest.UsageError):
        require_complete(expected, actual)


def test_skipped_test_cannot_publish_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    job = Inventory("formats")
    job.expected["formats"] = ["a", "b"]
    job.passed = ["a"]
    with pytest.raises(pytest.UsageError):
        job.verify()
    assert not output.exists()
    job.passed.append("b")
    job.verify()
    record("formats", ["b", "a"])
    first, second = output.read_text().splitlines()
    assert first.startswith("formats_inventory=") and first == second
