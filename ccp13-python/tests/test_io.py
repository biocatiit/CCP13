import numpy as np

from ccp13.io import read_bsl, read_intensity, write_bsl, write_intensity
from ccp13.models import BSLDataset, IntensityTable


def test_bsl_round_trip(tmp_path):
    source = BSLDataset(
        np.arange(24, dtype=np.float32).reshape(2, 3, 4),
        "first title",
        "second title",
    )
    header = tmp_path / "A01000.DAT"
    write_bsl(header, source)
    actual = read_bsl(header)
    np.testing.assert_array_equal(actual.data, source.data)
    assert actual.title1 == source.title1


def test_intensity_round_trip(tmp_path):
    source = IntensityTable(
        np.array([1, 2]),
        np.array([0, 1]),
        np.array([3, 3]),
        np.array([0.1, 0.2]),
        np.array([1, 2]),
        np.array([10.0, 20.0]),
        np.array([1.0, 2.0]),
        "bragg",
        (10.0, 10.0, 10.0, 90.0, 90.0, 90.0),
        0.01,
    )
    path = tmp_path / "intensity.dat"
    write_intensity(path, source)
    actual = read_intensity(path)
    np.testing.assert_allclose(actual.intensity, source.intensity)
    np.testing.assert_array_equal(actual.layer, source.layer)
    assert actual.cell == source.cell

