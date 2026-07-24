import numpy as np

from ccp13.lsqint import LSQINTConfig, Reflection, lsqint
from ccp13.models import BSLDataset


def test_lsqint_recovers_isolated_peak():
    yy, xx = np.indices((17, 17), dtype=float)
    profile = np.exp(-0.5 * (((xx - 8) / 1.5) ** 2 + ((yy - 8) / 1.5) ** 2))
    profile /= profile.sum()
    image = (7.0 + 120.0 * profile).astype(np.float32)
    dataset = BSLDataset(
        image,
        metadata={"x_min": 0.0, "x_step": 1.0, "y_min": 0.0, "y_step": 1.0},
    )
    result = lsqint(
        dataset,
        LSQINTConfig(
            mode="continuous",
            cell=(10.0,),
            reflections=[Reflection(0, 0, 8, 8.0)],
            radial_width=1.5,
            axial_width=1.5,
            background="global",
            nonnegative=True,
        ),
    )
    np.testing.assert_allclose(result.intensities.intensity, [120], rtol=0.05)
    assert result.r_factor < 0.05


def test_lsqint_maximum_entropy():
    image = np.zeros((9, 9), dtype=np.float32)
    image[4, 4] = 10
    result = lsqint(
        BSLDataset(
            image,
            metadata={"x_min": 0, "x_step": 1, "y_min": 0, "y_step": 1},
        ),
        LSQINTConfig(
            mode="continuous",
            cell=(10.0,),
            reflections=[Reflection(0, 0, 4, 4.0)],
            radial_width=0.4,
            axial_width=0.4,
            solver="maximum_entropy",
        ),
    )
    assert result.intensities.intensity[0] > 0

