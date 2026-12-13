"""Check image placement before OCR. No recognition engine needed on the host."""

from itertools import repeat

import pytest

from service.pdf_regions import raster_regions
from service.scans import Box


def test_tiled_grid_and_separate_regions() -> None:
    grid = [
        (x / 20, y / 20, (x + 1) / 20, (y + 1) / 20)
        for x in range(5, 15)
        for y in range(2, 10)
    ]
    text: Box = (0.25, 0.6, 0.75, 0.68)
    tiny: Box = (0, 0, 0.01, 0.01)
    expected = [(0.25, 0.1, 0.75, 0.5), text]
    # The grid is a single scan, but the banner below and the logo are separate.
    for tiles in (grid, list(reversed(grid))):
        assert raster_regions([text, *tiles, text, tiny, None]) == expected


def test_only_complete_seams_join() -> None:
    first: Box = (0.1, 0.1, 0.6, 0.3)
    almost: Box = (0.1, 0.300001, 0.6, 0.5)
    assert raster_regions([almost, first]) == [(0.1, 0.1, 0.6, 0.5)]
    for separate in [
        (0.6, 0.3, 0.9, 0.6),  # corner
        (0.2, 0.3, 0.6, 0.6),  # partial edge
        (0.1, 0.33, 0.6, 0.6),  # gutter
        (0.1, 0.2, 0.6, 0.6),  # overlay
    ]:
        assert raster_regions([separate, first]) == [first, separate]


def test_region_and_placement_limits_are_independent() -> None:
    boxes = [(0.0, y / 12, 1.0, y / 12 + 0.05) for y in range(11)]
    assert raster_regions(boxes[:10]) == boxes[:10]
    with pytest.raises(ValueError, match="parser_limit"):
        raster_regions(boxes)
    assert raster_regions(repeat(boxes[0], 1024)) == [boxes[0]]
    with pytest.raises(ValueError, match="parser_limit"):
        raster_regions(repeat(boxes[0], 1025))
