import numpy as np

from ccp13.fd2bsl import FD2BSLConfig, fd2bsl
from ccp13.fdscale import FDScaleConfig, fdscale
from ccp13.lsqint import LSQINTConfig, Reflection, lsqint
from ccp13.models import BSLDataset


def test_lsqint_scale_fd2bsl_pipeline():
    yy, xx = np.indices((17, 17), dtype=float)
    image = np.zeros((17, 17), dtype=np.float32)
    reflections = []
    for layer, radius, amount in [(4, 4.0, 20.0), (6, 8.0, 40.0), (8, 12.0, 60.0)]:
        peak = np.exp(-0.5 * (((xx - radius) / 0.6) ** 2 + ((yy - layer) / 0.6) ** 2))
        image += (amount * peak / peak.sum()).astype(np.float32)
        reflections.append(Reflection(0, 0, layer, radius))
    dataset = BSLDataset(
        image,
        metadata={"x_min": 0, "x_step": 1, "y_min": 0, "y_step": 1},
    )
    table = lsqint(
        dataset,
        LSQINTConfig(
            mode="continuous",
            cell=(10.0,),
            reflections=reflections,
            radial_width=0.6,
            axial_width=0.6,
            nonnegative=True,
        ),
    ).intensities
    table.sigma[:] = 0.1
    scaled = fdscale(
        [table, table],
        FDScaleConfig(method="common", sigma_scale=0, merge=True),
    ).merged
    assert scaled is not None
    output = fd2bsl(
        scaled,
        FD2BSLConfig(pixels=8, sigma_cutoff=0, radius_min=4, radius_max=12),
    )
    assert output.rasters == 5

