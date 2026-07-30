from pathlib import Path

import numpy as np
import pytest
import tifffile

from ccp13.io import read_bsl
from scripts.tif_to_bsl import convert_tiff


def test_convert_single_image(tmp_path: Path) -> None:
    source = np.arange(20, dtype=np.uint16).reshape(4, 5)
    tiff_path = tmp_path / "detector.tif"
    header_path = tmp_path / "A01000.IMG"
    tifffile.imwrite(tiff_path, source)

    header, binary = convert_tiff(tiff_path, header_path)

    assert header == header_path
    assert binary == tmp_path / "A01001.IMG"
    actual = read_bsl(header_path)
    np.testing.assert_array_equal(actual.data, source[np.newaxis, ...])
    assert actual.title1 == "detector.tif"


def test_convert_image_stack(tmp_path: Path) -> None:
    source = np.arange(60, dtype=np.float32).reshape(3, 4, 5)
    tiff_path = tmp_path / "stack.tiff"
    header_path = tmp_path / "B02000.DAT"
    tifffile.imwrite(tiff_path, source, metadata={"axes": "ZYX"}, photometric="minisblack")

    convert_tiff(tiff_path, header_path, title1="Detector stack", byte_order=">")

    actual = read_bsl(header_path, byte_order=">")
    np.testing.assert_array_equal(actual.data, source)
    assert actual.title1 == "Detector stack"
    assert actual.frames == 3


def test_reject_colour_image(tmp_path: Path) -> None:
    tiff_path = tmp_path / "colour.tif"
    tifffile.imwrite(tiff_path, np.zeros((4, 5, 3), dtype=np.uint8), photometric="rgb")

    with pytest.raises(ValueError, match="grayscale"):
        convert_tiff(tiff_path, tmp_path / "A01000.IMG")
