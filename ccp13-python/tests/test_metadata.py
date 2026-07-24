from ccp13.io import _title_metadata


def test_legacy_reciprocal_metadata():
    metadata = _title_metadata(
        "CARTN IMAGE    64 0.218750E-03 0.000000    64 0.218750E-03 0.000000"
    )
    assert metadata["coordinate_mode"] == "cartesian"
    assert metadata["x_step"] == 0.00021875
    assert metadata["y_min"] == 0


def test_python_reciprocal_metadata():
    metadata = _title_metadata(
        "{'x_min': 0.0, 'x_step': 0.1, 'y_min': 0.0, 'y_step': 0.2}"
    )
    assert metadata["x_step"] == 0.1
    assert metadata["y_step"] == 0.2

