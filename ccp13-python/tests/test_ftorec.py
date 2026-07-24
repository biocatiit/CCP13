import numpy as np

from ccp13.ftorec import FTORECConfig, ftorec
from ccp13.models import BSLDataset, INVALID_PIXEL


def test_ftorec_average_remap():
    image = np.ones((1, 16, 16), dtype=np.float32)
    result = ftorec(
        BSLDataset(image),
        FTORECConfig(
            distance=1000,
            centre_x=8.5,
            centre_y=8.5,
            bins_r=16,
            bins_z=16,
            d_max=0.02,
            mapping_mode="average",
        ),
    )
    assert result.reciprocal.data.shape == (1, 16, 16)
    assert np.any(result.reciprocal.data > INVALID_PIXEL)
    assert result.counts.shape == (16, 16)


def test_ftorec_polar_interpolation():
    yy, xx = np.indices((16, 16))
    image = (xx + yy + 1).astype(np.float32)[None]
    result = ftorec(
        BSLDataset(image),
        FTORECConfig(
            distance=1000,
            centre_x=8.5,
            centre_y=8.5,
            bins_r=8,
            bins_z=8,
            d_max=0.02,
            coordinate_mode="polar",
            mapping_mode="interpolate",
        ),
    )
    assert result.reciprocal.data.shape == (1, 8, 8)

