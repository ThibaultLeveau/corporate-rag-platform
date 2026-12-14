"""Distinguish faint printed content from blank sheets without replacing the evidence."""

from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageChops

from service import embeddings, page_jobs, review, scan_quality, scans
from service.blocks import CaptureSettings, Region
from tests import fixtures
from tests.ocr_checks import degraded
from tests.test_access import add, organization
from tests.test_knowledge import assign, drain, publish

TEXT = "P1 sous 15 minutes"


@pytest.mark.parametrize("mode", ["clean", "pale", "noise", "pale-noise"])
def test_filtered_scan_keeps_the_same_coordinates_and_original(mode: str) -> None:
    raw = degraded(TEXT, mode, 0, "png")
    with Image.open(BytesIO(raw)) as original:
        original.load()
        assert scan_quality.has_ink(original)
        before = original.tobytes()
        assert not scan_quality.has_ink(Image.new("L", original.size, 245))

        def see(
            source: Image.Image, settings: CaptureSettings
        ) -> tuple[list[scans.Line], float, tuple[int, int]]:
            assert source.size == original.size
            assert source.histogram()[0] > 1000
            assert source.crop((880, 80, 1130, 190)).histogram()[0] < 5
            return [scans.Line(TEXT, (45, 70, 485, 115), 99)], 0.0, source.size

        with patch.object(scans, "orient", side_effect=see) as orient:
            assert (
                scans.read_frame(original, 1, 1, CaptureSettings(enabled=False)).status
                == "disabled"
            )
            orient.assert_not_called()
            result = scans.read_frame(original, 1, 1, CaptureSettings())
        assert before == original.tobytes()
        assert result.status == "ocr" and result.chunks[0].body == TEXT
        region = result.chunks[0].location
        assert isinstance(region, Region)
        assert (
            region.left == 45 / original.width
            and region.bottom == 115 / original.height
        )
        metadata = region.model_dump().get("adjustment")
        if mode == "clean":
            assert not metadata and not review.requires_review(
                CaptureSettings(), result.chunks
            )
        else:
            assert metadata
            assert metadata["denoise"] == ("noise" in mode)
            assert (metadata["black"] > 0) == ("pale" in mode)
            assert review.requires_review(CaptureSettings(), result.chunks)


def test_preview_is_explicit_and_never_exposes_unreviewed_content(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    member = add(owner, org)
    other, _ = organization(operator, "Outside")
    raw = degraded(TEXT, "pale", 0, "png")
    doc = org + "/documents/" + publish(owner, org, "Atlas", raw, "png")
    url = doc + "/versions/1"
    with patch.object(
        scans,
        "orient",
        return_value=([scans.Line(TEXT, (45, 70, 485, 115), 99)], 0.0, (1400, 320)),
    ):
        result = scans.image_page("png", raw, CaptureSettings(), 1)
    with (
        patch.object(page_jobs, "parse_image", return_value=result),
        patch.object(embeddings, "remote", side_effect=fixtures.vectors),
        patch.object(embeddings, "embed", wraps=embeddings.embed) as encode,
    ):
        drain()
        encode.assert_not_called()
        assert owner.get(doc).json()["latest"]["details"]["state"] == "review"
        location = owner.get(url + "/review").json()["items"][0]["chunk"]["location"]
        assert location["adjustment"]["black"] >= 235
        region = url + "/regions/1"
        enhanced = region + "?enhanced=true"
        assert member.get(enhanced).status_code == 403
        assert other.get(region).status_code == other.get(enhanced).status_code == 404
        assign(owner, org, member, [], common=True)

        def revoke(*args: object) -> bytes:
            assign(owner, org, member, [])
            return b"revoked-adjustment"

        with patch.object(review, "render", side_effect=revoke) as rendering:
            refused = member.get(enhanced)
            rendering.assert_called_once()
            assert (
                refused.status_code == 403
                and b"revoked-adjustment" not in refused.content
            )
        before = owner.get(region).raise_for_status().content
        response = owner.get(enhanced).raise_for_status()
        assert "no-store" in response.headers["cache-control"]
        with (
            Image.open(BytesIO(before)) as a,
            Image.open(BytesIO(response.content)) as b,
        ):
            assert a.size == b.size
            assert ImageChops.difference(a, b).getbbox()
            assert a.getchannel("R").histogram()[0] < b.getchannel("R").histogram()[0]
        owner.post(
            url + "/review", json={"revision": 1, "action": "approve"}
        ).raise_for_status()
        drain()
        assert encode.call_args.args[-1] == [TEXT]
        assert member.get(doc + "/passages").json()[0]["location"] == location
        assert member.get(region).content == before
        assert member.get(enhanced).content == response.content
        assert member.get(url + "/file?original=true").content == raw
        assert other.get(region).status_code == other.get(enhanced).status_code == 404
        owner.delete(doc).raise_for_status()
        assert member.get(enhanced).status_code == 404
