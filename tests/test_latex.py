"""Static LaTeX reading must not run TeX or index its hidden instructions."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from service import embeddings, ingestion
from service.errors import Problem
from service.extract import parse
from tests import fixtures
from tests.test_access import organization
from tests.test_article_attachments import BINARY, reserve
from tests.test_articles import start
from tests.test_attachment_citations import publish as publish_article
from tests.test_knowledge import drain, publish
from tests.test_word_sources import PATH, PROOF, document


@pytest.mark.parametrize("fmt", ["tex", "latex"])
def test_visible_text_only_and_physical_lines(fmt: str) -> None:
    chunks = ingestion.extract(fmt, document(fmt).replace(b"\n", b"\r\n"))
    assert [c.body for c in chunks] == [
        "Atlas Belgique",
        "Escalade",
        "Support P1 sous 45 minutes.",
        "Atlas France",
        "Escalade",
        PROOF,
        "Référence INC-0427",
        "Contacter la permanence.",
        "Archiver le dossier.",
        "Conservation 90 jours",
        "Calcul",
        "Objectif de disponibilité à 99,9 %.",
        r"T = \frac{60}{4}",
    ]
    assert "MASKED" not in str(chunks)
    places = [c.model_dump()["location"] for c in chunks]
    assert places[5]["path"] == PATH and places[5]["block"] == 6
    assert places[5]["lines"] == {"kind": "lines", "start": 13, "end": 14}
    assert [p["role"] for p in places[6:10]] == ["footnote", "list", "list", "footnote"]
    assert places[12]["lines"]["start"] == 22 and places[12]["lines"]["end"] == 24


def test_maketitle_leads_back_to_the_title_definition() -> None:
    data = r"""\documentclass{article}
\title{Atlas
France}
\date{\today}
\author{MASKED}
\begin{document}
\maketitle
\section{Marché}
Contrat.
\end{document}
""".encode()
    chunks = parse("tex", data)
    assert [c.body for c in chunks] == ["Atlas France", "Marché", "Contrat."]
    assert chunks[-1].section == "Atlas France › Marché"
    assert chunks[0].model_dump()["location"]["lines"] == {
        "kind": "lines",
        "start": 2,
        "end": 3,
    }
    assert "MASKED" not in str(chunks)


@pytest.mark.parametrize(
    "body", [r"\maketitle", r"\date{\today}", r"x\enskip y\enskip z\unknown"]
)
def test_declarations_in_body_and_missing_title_fail_closed(body: str) -> None:
    with pytest.raises(ValueError, match="invalid_file"):
        parse("tex", file(body))


def file(body: str) -> bytes:
    return (
        "\\documentclass{article}\n\\begin{document}\n" + body + "\n\\end{document}\n"
    ).encode()


def test_accents_math_nested_items_and_comments() -> None:
    data = file(r"""
\section[Masked]{R\'eseau \textbf{A \& B}}
\begin{itemize}
\item Dur\'ee $t \leq 12$ h.
\begin{itemize}\item r\^ole de \emph{l'\'equipe}\end{itemize}
\item 10\% et \#2.
\end{itemize}
\subsection*{Dépannage}
Identi% MASKED
fiant INC\_0427. % MASKED
\par Fin.
""")
    with (
        patch("subprocess.Popen", side_effect=AssertionError),
        patch("socket.socket", side_effect=AssertionError),
    ):
        chunks = parse("tex", data)
    assert [c.body for c in chunks] == [
        "Réseau A & B",
        r"Durée $t \leq 12$ h.",
        "rôle de l'équipe",
        "10% et #2.",
        "Dépannage",
        "Identifiant INC_0427.",
        "Fin.",
    ]
    assert chunks[2].model_dump()["location"]["level"] == 2
    assert "masked" not in str(chunks).lower()


@pytest.mark.parametrize(
    "bad",
    [
        r"\input{local}",
        r"\include{local}",
        r"\write18{test}",
        r"\includegraphics{local}",
        r"\def\a{Secret}",
        r"\newcommand{\a}{Secret}",
        r"\iffalse MASKED\fi",
        r"\color{white}MASKED",
        r"\phantom{MASKED}",
        r"\textbf{broken",
        r"\section{Title}}",
        r"\section{}",
        r"\begin{itemize}\item X\end{quote}",
        r"\begin{comment}MASKED\end{comment}",
        r"\item X",
        r"\label{key",
        r"$$a \input{b}$$",
        r"\[a+b\)",
        r"$a+b",
        r"\csname text\endcsname",
        r"\catcode%s",
        r"^^5cinput{a}",
        r"\verb+unclosed",
        r"\textbf{A\footnote{X\footnote{Y}}}",
        r"\end{document}PRIVATE",
        r"\begin{document}",
        r"\begin{itemize}bad\end{itemize}",
    ],
)
def test_reject_dynamic_or_ambiguous_document(bad: str) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("tex", file("Atlas\n" + bad))


@pytest.mark.parametrize(
    "bad",
    [
        b"Atlas",
        b"% \\begin{document}Atlas",
        b"\\documentclass{article}\nAtlas",
        file("Atlas").replace(b"\\begin", b"\\input{file}\n\\begin"),
        file("Atlas").replace(b"\\begin", b"\\usepackage{unknown}\n\\begin"),
        file("Atlas") + b"second",
    ],
)
def test_reject_unverified_preamble_and_trailer(bad: bytes) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("latex", bad)


@pytest.mark.parametrize(
    "body", ["{" * 34 + "x" + "}" * 34, "\\section{A}\n" * 1201, "a" * 160001]
)
def test_work_limits(body: str) -> None:
    with pytest.raises(Problem, match="parser_limit"):
        ingestion.extract("tex", file(body))


@pytest.mark.parametrize("shared", [False, True])
def test_attachment_section_is_bound_to_the_checked_file(
    operator: TestClient, shared: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    draft = start(owner, org, markdown="Policies")
    data = document("latex")
    slot = reserve(owner, draft, data, "Manual.latex", downloadable=shared)
    owner.put(
        slot + "/file?revision=2", content=data, headers=BINARY
    ).raise_for_status()
    drain()
    doc = publish_article(owner, draft)
    drain()
    url = org + "/documents/" + doc
    items = owner.get(url + "/passages").raise_for_status().json()
    assert len(items) == 14
    proof = next(p for p in items if p["body"] == PROOF)
    assert proof["origin"]["attachment"]["downloadable"] is shared
    path = org + "/citations/" + proof["id"] + "/section"
    response = owner.get(path).raise_for_status().json()
    assert response["anchor"]["lines"]["start"] == 13 and "MASKED" not in str(response)
    owner.delete(url).raise_for_status()
    assert owner.get(path).status_code == 404


def test_long_paragraph_keeps_exact_code_points(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    data = file("\\section{Atlas}\n" + ("🧭 Opérations e\u0301quipe.\n" * 80) + PROOF)
    doc = publish(owner, org, "Atlas", data, "tex")
    drain()
    items = owner.get(org + "/documents/" + doc + "/passages").raise_for_status().json()
    assert len(items) > 3
    target = items[-1]
    result = (
        owner.get(org + "/citations/" + target["id"] + "/section")
        .raise_for_status()
        .json()
    )
    assert result["anchor"]["lines"] == {"kind": "lines", "start": 4, "end": 84}
    text = result["items"][1]["text"]
    assert text[result["start"] : result["end"]] == target["body"] and text.endswith(
        PROOF
    )
