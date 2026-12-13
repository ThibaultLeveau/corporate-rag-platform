"""Private clipboard conversion must not create drafts or resolve pasted resources."""

from unittest.mock import DEFAULT, patch

import pytest
from fastapi.testclient import TestClient

from service import edition, embeddings, generation, parsers
from tests.test_access import add, organization
from tests.test_knowledge import assign

WORD = """<html xmlns:o="urn:schemas-microsoft-com:office:office">
<head><style>.MsoNormal {color:red}</style><title>hidden-title</title></head>
<body><!--StartFragment-->
<p class=MsoHeading2>Incident P1<o:p></o:p></p>
<p class=MsoNormal>Appeler <b>Atlas</b> sous <i>15 minutes</i>.</p>
<p class=MsoListParagraph style="mso-list:l0 level1 lfo1">
<span style="mso-list:Ignore">1.<span>&nbsp;&nbsp;</span></span>Ouvrir le journal</p>
<p class=MsoListParagraph style="mso-list:l0 level1 lfo1">
<span style="mso-list:Ignore">2. </span>Informer le responsable</p>
<table class=MsoTableGrid><tr><td><p>Site</p></td><td>Délai</td></tr>
<tr><td>Atlas</td><td>15 minutes</td></tr></table>
<blockquote>En cas de doute, consulter <a href="https://atlas.example.com/a" target="_self">la fiche</a>.</blockquote>
<pre>VDD_IO = 3.4\n  log()</pre>
<!--EndFragment--></body></html>"""


def test_word_clipboard(operator: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    path = org + "/article-paste"
    assert author.post(path, json={"html": WORD}).status_code == 403
    assign(owner, org, author, [], common=True)
    with (
        patch.object(embeddings, "embed") as sent,
        patch.object(generation, "complete") as chat,
    ):
        result = author.post(path, json={"html": WORD}).raise_for_status().json()
        sent.assert_not_called()
        chat.assert_not_called()
    source = result["markdown"]
    assert "hidden-title" not in source and "Mso" not in source
    for part in (
        "## Incident P1",
        "Appeler **Atlas** sous *15 minutes*.",
        "1. Ouvrir le journal\n2. Informer le responsable",
        "| Site | Délai |",
        "| Atlas | 15 minutes |",
        "> En cas de doute, consulter [la fiche](https://atlas.example.com/a).",
        "VDD_IO = 3.4\n  log()",
    ):
        assert part in source, source
    assert author.get(org + "/article-drafts").json()["total"] == 0
    assert "VDD_IO" not in caplog.text
    draft = (
        author.post(
            org + "/article-drafts", json={"title": "Support", "markdown": source}
        )
        .raise_for_status()
        .json()
    )
    assert [b["kind"] for b in draft["structure"]["blocks"]] == [
        "heading",
        "paragraph",
        "list",
        "table",
        "quote",
        "code",
    ]
    assert owner.get(org + "/article-drafts/" + draft["id"]).status_code == 404
    assert (
        author.get(org + "/article-drafts/" + draft["id"] + "/markdown?revision=1").text
        == source
    )


def test_removal_of_active_or_hidden_elements(operator: TestClient) -> None:
    owner, org = organization(operator)
    html = """<h2 onclick="bad()">Atlas</h2><p hidden>SECRET</p><p style="display: none">SECRET</p>
    <span style="opacity: 0">SECRET</span><span style="font-size: 0px;">SECRET</span><p aria-hidden="true">SECRET</p><iframe src="https://elsewhere.invalid">SECRET</iframe>
    <div><script>SECRET</script><svg><text>SECRET</text></svg><object>SECRET</object>
    <img alt="SECRET" src="https://elsewhere.invalid/x"><a href="javascript:bad()">label</a>
    <a href="https://user:pass@elsewhere.invalid">credentials</a></div>
    <p>[Phish](https://elsewhere.invalid) &lt;script&gt;</p>
    <ul><li>Keep this</li><li>Also <strong>this</strong></li></ul>"""
    result = (
        owner.post(org + "/article-paste", json={"html": html})
        .raise_for_status()
        .json()
    )
    assert result["filtered"]
    source = result["markdown"]
    for hidden in (
        "SECRET",
        "javascript",
        "bad()",
        "<script>",
        "![",
        "user:pass",
        "](https://elsewhere",
    ):
        assert hidden not in source
    for token in edition.parser().parse(source):
        assert not any(
            child.type in {"link_open", "image", "html_inline"}
            for child in token.children or []
        )
    assert "label" in source and "credentials" in source
    assert "- Keep this\n- Also **this**" in source


@pytest.mark.parametrize(
    "html",
    [
        "",
        "<script>hidden</script>",
        "<img src=x>",
        "<table><tr><td colspan=3>Multi</td></tr></table>",
        "<table><tr><td><table></table></td></tr></table>",
        "<p>nul\x00</p>",
        "<div>" * 70 + "text" + "</div>" * 70,
        "x" * 120001,
    ],
)
def test_unusable_or_excessive_paste(operator: TestClient, html: str) -> None:
    owner, org = organization(operator)
    assert owner.post(org + "/article-paste", json={"html": html}).status_code == 422


def test_revocation_during_conversion(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)

    def revoke(*args: object) -> object:
        assign(owner, org, author, [])
        return DEFAULT

    with patch.object(parsers, "run", wraps=parsers.run, side_effect=revoke):
        response = author.post(org + "/article-paste", json={"html": WORD})
    assert response.status_code == 403 and "VDD_IO" not in response.text
