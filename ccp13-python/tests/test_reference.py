import os
import subprocess
from pathlib import Path

import pytest


@pytest.mark.reference
@pytest.mark.parametrize("name", ["ftorec", "lsqint", "fdscale", "fd2bsl"])
def test_legacy_eof_smoke(name):
    default = Path(__file__).parents[1] / "build" / "legacy" / "bin"
    binary_dir = Path(os.environ.get("CCP13_LEGACY_BIN", default))
    executable = binary_dir / name
    if not executable.is_file():
        pytest.skip("legacy reference binaries have not been built")
    completed = subprocess.run(
        [str(executable)],
        input=b"",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=5,
        check=False,
    )
    assert completed.returncode >= 0

