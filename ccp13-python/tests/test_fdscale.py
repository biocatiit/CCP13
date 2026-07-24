import numpy as np

from ccp13.fdscale import FDScaleConfig, fdscale
from ccp13.models import IntensityTable


def _table(scale):
    return IntensityTable(
        np.array([1, 2, 3]),
        np.zeros(3, dtype=int),
        np.zeros(3, dtype=int),
        np.array([0.1, 0.2, 0.3]),
        np.ones(3, dtype=int),
        scale * np.array([10.0, 20.0, 30.0]),
        np.ones(3),
        "continuous",
        (10.0,),
        0.01,
    )


def test_common_scale_and_merge():
    result = fdscale(
        [_table(1.0), _table(0.5)],
        FDScaleConfig(method="common", sigma_scale=0, sigma_output=0, merge=True),
    )
    np.testing.assert_allclose(result.scale_factors, [1.0, 2.0], rtol=1e-12)
    assert result.merged is not None
    np.testing.assert_allclose(result.merged.intensity, [10, 20, 30])


def test_sums_scale():
    result = fdscale(
        [_table(1.0), _table(0.25)],
        FDScaleConfig(method="sums", bins=1, sigma_scale=0),
    )
    np.testing.assert_allclose(result.scale_factors, [1.0, 4.0])

