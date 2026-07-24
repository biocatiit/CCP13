import numpy as np

from ccp13.fd2bsl import FD2BSLConfig, fd2bsl
from ccp13.models import IntensityTable


def test_fd2bsl_groups_layer_lines():
    table = IntensityTable(
        np.zeros(6, dtype=int),
        np.zeros(6, dtype=int),
        np.array([0, 0, 0, 1, 1, 1]),
        np.tile([0.1, 0.2, 0.3], 2),
        np.ones(6, dtype=int),
        np.array([10, 20, 30, 20, 30, 40], dtype=float),
        np.ones(6),
        "continuous",
        (10.0,),
    )
    result = fd2bsl(
        table,
        FD2BSLConfig(pixels=5, sigma_cutoff=0, radius_min=0.1, radius_max=0.3),
    )
    assert result.data.shape == (1, 2, 5)
    np.testing.assert_allclose(result.data[0, 0, [0, 2, 4]], [10, 20, 30])

