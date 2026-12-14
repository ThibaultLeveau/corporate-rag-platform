"""Check the real pytest collections on both runners against the unsplit suite."""

import argparse
import hashlib
import os
from collections import Counter

import pytest

# Keep files together for module fixtures. New files go to core by default.
FORMAT_MODULES = frozenset(
    [
        "binary_word",
        "data_paths",
        "data_readers",
        "drawio",
        "excel",
        "formats",
        "handbooks",
        "image_pages",
        "keynote",
        "keynote_capture",
        "latex",
        "log_events",
        "markdown_sources",
        "numbers",
        "odp_capture",
        "pages",
        "pdf_columns",
        "pdf_fields",
        "pdf_layers",
        "pdf_layout",
        "pdf_regions",
        "pdf_tables",
        "powerpoint",
        "ppt_capture",
        "presentations",
        "publications",
        "rich_text",
        "sheet_context",
        "sheet_issues",
        "slide_capture",
        "slide_migration",
        "source_code",
        "svg",
        "svg_history",
        "text_sources",
        "visio",
        "web_sources",
        "word_migration",
        "word_pictures",
        "word_sources",
        "word_visibility",
        "xlsb",
        "xml_sources",
    ]
)


def group(item: pytest.Item) -> str:
    module = item.path.stem.removeprefix("test_")
    return "formats" if module in FORMAT_MODULES else "core"


def require_complete(expected: list[str], actual: list[str]) -> None:
    if not expected or len(set(expected)) != len(expected):
        raise pytest.UsageError("Empty or duplicate pytest inventory")
    if Counter(expected) != Counter(actual):
        raise pytest.UsageError("Missing or repeated pytest cases")


def record(name: str, cases: list[str]) -> None:
    digest = hashlib.sha256("\n".join(sorted(cases)).encode()).hexdigest()
    print(f"Verified {len(cases)} Python tests for {name} ({digest})")
    if output := os.getenv("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as file:
            print(f"{name}_inventory={digest}", file=file)


class Inventory:
    def __init__(self, selection: str) -> None:
        self.selection = selection
        self.expected: dict[str, list[str]] = {"core": [], "formats": []}
        self.passed: list[str] = []

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, items: list[pytest.Item]) -> None:
        for item in items:
            self.expected[group(item)].append(item.nodeid)
        core, formats = self.expected.values()
        if not core or not formats:
            raise pytest.UsageError("Each Python test group must be nonempty")
        require_complete([item.nodeid for item in items], core + formats)
        if self.selection != "inventory":
            items[:] = [item for item in items if group(item) == self.selection]

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when == "call" and report.passed:
            self.passed.append(report.nodeid)

    def verify(self) -> None:
        if self.selection == "inventory":
            for name, cases in self.expected.items():
                record(name, cases)
        else:
            require_complete(self.expected[self.selection], self.passed)
            record(self.selection, self.passed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=["core", "formats", "inventory"])
    suite = parser.parse_args().suite
    inventory = Inventory(suite)
    args = ["-qq", "--collect-only"] if suite == "inventory" else ["-q"]
    result = pytest.main(args, plugins=[inventory])
    if result:
        raise SystemExit(result)
    inventory.verify()
