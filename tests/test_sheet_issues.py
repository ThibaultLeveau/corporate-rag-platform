"""Warnings must identify absent results without creating indexable evidence."""

from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

import pytest
import xlwt  # type: ignore[import-untyped]
from fastapi.testclient import TestClient

from service import embeddings, generation, ingestion
from service.blocks import Chunk
from service.errors import Problem
from service.sheet_issues import SheetIssues
from tests import fixtures, office
from tests import test_attachment_citations as attachments
from tests.price_book import workbook
from tests.test_access import add, create, organization
from tests.test_articles import start
from tests.test_knowledge import assign, configured, drain, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def xlsx(*, only_formula: bool = False) -> bytes:
    cached = "" if only_formula else '<c r="A2"><f>67-67</f><v>0</v></c>'
    return office.spreadsheet(
        extra={
            "xl/worksheets/duties.xml": f"""<worksheet xmlns="{office.S}">
        <cols><col min="2" max="2" hidden="1"/></cols>
        <sheetData>
        <row r="1" hidden="1"><c r="A1"><f>Private</f></c></row>
        <row r="2">{cached}<c r="B2"><f>Other</f></c>
        <c r="C2"><f>Missing</f></c><c r="D2" t="e"><v>#REF!</v></c>
        <c r="E2"/><c r="F2" s="1"><f>Hidden</f></c></row>
        </sheetData></worksheet>""",
            "xl/styles.xml": f"""<styleSheet xmlns="{office.S}">
         <numFmts><numFmt numFmtId="170" formatCode=";;;"/></numFmts>
         <cellXfs><xf numFmtId="0"/><xf numFmtId="170"/></cellXfs></styleSheet>""",
        }
    )


def xls() -> bytes:
    book = xlwt.Workbook()
    tab = book.add_sheet("Atlas")
    tab.write(0, 0, 0)
    tab.row(1).set_cell_error(1, 7)
    tab.row(1).set_cell_error(2, 7)
    tab.col(1).hidden = True
    tab.row(2).set_cell_error(1, 7)
    tab.row(2).hidden = True
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def ods() -> bytes:
    with ZipFile(BytesIO(office.odf("ods"))) as archive:
        contents = {entry: archive.read(entry).decode() for entry in archive.namelist()}
    contents["content.xml"] = contents["content.xml"].replace(
        '<table:table-row table:number-rows-repeated="4"/>',
        """<table:table-column/><table:table-column table:visibility="collapse"/>
        <table:table-row table:number-rows-repeated="3">
          <table:table-cell table:formula="of:=SUM([.A5])"/>
          <table:table-cell table:formula="of:=Hidden"/>
          <table:table-cell office:value-type="error"><text:p>#REF!</text:p></table:table-cell>
          <table:table-cell table:formula="of:=12-12" office:value-type="float" office:value="0"/>
        </table:table-row>
        <table:table-row table:visibility="collapse"><table:table-cell table:formula="of:=Hidden"/></table:table-row>""",
    )
    return office.package(contents)


@pytest.mark.parametrize(
    ("fmt", "source", "missing", "errors", "addresses"),
    [
        ("xlsx", xlsx(), 1, 1, ["C2", "D2"]),
        ("xls", xls(), 0, 1, ["C2"]),
        ("ods", ods(), 3, 3, ["A1", "C1", "A2", "C2", "A3", "C3"]),
    ],
)
def test_unavailable_values_are_never_passages(
    operator: TestClient,
    fmt: str,
    source: bytes,
    missing: int,
    errors: int,
    addresses: list[str],
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", source, fmt)
    drain()
    path = org + "/documents/" + doc
    records = owner.get(path + "/passages").raise_for_status().json()
    assert records[0]["location"]["value"] == "0"
    assert all(item["location"]["address"] not in addresses for item in records)
    diagnostic = owner.get(path + "/versions/1/diagnostic").raise_for_status().json()
    notices = diagnostic["quality"]["cell_issues"]
    assert notices["missing"] == missing and notices["errors"] == errors
    assert [s["address"] for s in notices["samples"]] == addresses
    assert all(s["sheet"] == "Atlas" for s in notices["samples"])
    for private in ("#REF!", "Missing", "Hidden", "67-67", "of:="):
        assert private not in str(records) and private not in str(diagnostic)


def test_no_facts_without_cached_values() -> None:
    with pytest.raises(Problem, match="unresolved_cells"):
        ingestion.extract("xlsx", xlsx(only_formula=True))


def test_large_sparse_sheet_has_bounded_samples() -> None:
    report = SheetIssues()
    report.record("Atlas", 1, {1: "missing", 4: "error"}, repeats=1048576)
    chunks = list(report.extract(iter([Chunk(body="Atlas")])))
    assert len(chunks) == 1
    issues = chunks[0].cell_issues
    assert issues and issues.missing == issues.errors == 1048576
    assert len(issues.samples) == 20
    assert issues.samples[-1].address == "D10"


def test_identical_attachment_coordinates_have_distinct_origins(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    path = start(owner, org, markdown="## Atlas\n\nReference")
    first = attachments.attach(owner, path, workbook(), "First.xlsx")
    second = attachments.attach(owner, path, workbook(), "Second.xlsx", 2)
    doc = attachments.publish(owner, path, 3)
    drain()
    url = org + "/documents/" + doc + "/versions/1/diagnostic"
    data = owner.get(url).raise_for_status().json()
    assert data["cell_issue_files"] == {first: "First.xlsx", second: "Second.xlsx"}
    report = data["quality"]["cell_issues"]
    assert report["missing"] == 4 and report["errors"] == 0
    assert sorted(s["attachment_id"] for s in report["samples"]) == sorted(
        [first, second] * 2
    )


def test_failed_empty_workbook_has_actionable_diagnostic(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "No cache", xlsx(only_formula=True), "xlsx")
    drain()
    path = org + "/documents/" + doc + "/versions/1/diagnostic"
    data = owner.get(path).raise_for_status().json()
    assert data["error"] == "unresolved_cells" and not data["retryable"]


def test_review_diagnostic_and_revocation(operator: TestClient) -> None:
    owner, org = organization(operator)
    outsider, _ = organization(operator, "Orion")
    configured(owner, org, "prices")
    author = add(owner, org)
    root = create(owner, org, "branches", "Sales")
    team = create(owner, org, "teams", "Atlas", root)
    assign(owner, org, author, [team])
    owner.put(org + "/capture", json={"validation": "all"}).raise_for_status()
    doc = publish(author, org, "Atlas", workbook(), "xlsx", team_id=team)
    drain()
    version = org + "/documents/" + doc + "/versions/1"
    route = version + "/diagnostic"
    expected = {
        "missing": 2,
        "errors": 0,
        "samples": [
            {"sheet": f"Tarifs {year}", "address": "F12", "reason": "missing"}
            for year in (2025, 2026)
        ],
    }
    assert author.get(route).json()["quality"]["cell_issues"] == expected
    assert outsider.get(route).status_code == owner.get(route).status_code == 404
    author.post(
        version + "/review", json={"revision": 1, "action": "approve"}
    ).raise_for_status()
    drain()
    assert author.get(route).json()["quality"]["cell_issues"] == expected
    query = {"team_id": team, "question": "Quel est le tarif Pro 2026 ?"}
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        turn = (
            author.post(org + "/answers", json=query)
            .raise_for_status()
            .json()["turns"][0]
        )
    sent = str(outbound.call_args.args[-1])
    assert "149 € HT" in sent and "149 € HT" in turn["answer"]
    for hidden in ("100+200", "MASKED", "999 €", "F12", "cell_issues"):
        assert hidden not in sent
    assign(owner, org, author, [])
    assert author.get(route).status_code == 404
