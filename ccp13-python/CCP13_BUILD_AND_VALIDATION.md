# Building and validating the CCP13 fibre-diffraction tools

This repository contains the original Fortran/C implementations and a modern
headless Python package in `ccp13-python/`. The legacy binaries are retained as
scientific references; normal Python users do not need a Fortran compiler.

> **Validation status:** synthetic tests exercise all Python entry points, but a
> real experimental dataset and domain-expert review are still required before
> the Python results should be treated as production-equivalent.

### Current parity status

The current implementation is a tested functional port, not yet a declaration
of full numerical parity:

- BSL and intensity I/O round-trip, including legacy reciprocal-axis metadata.
- FD2BSL supports filtering, layer grouping, ESD output, and cubic interpolation;
  exact FITPACK tension-spline equivalence remains to be demonstrated.
- FDSCALE supports common, binned, and Rsym scaling plus weighted merging;
  legacy uncertainty propagation still needs golden-case validation.
- FTOREC supports Cartesian/polar coordinates, average/interpolate modes,
  rotations, film corrections, invalid pixels, and standard deviations.
  The first synthetic average comparison has matching shape and valid-bin count,
  but 58/4096 values exceed tolerance, so parity remains blocked.
- LSQINT supports supplied Bragg/continuous reflections, normalized profiles,
  documented background families, least squares, maximum entropy, nonnegative
  fitting, calculated images, covariance, and width refinement. Automatic
  space-group reflection generation and exact legacy profile-selection rules
  remain to be ported.
- `ccp13 legacy` currently runs an available reference executable with an
  existing command stream. Translating every historical prompt stream directly
  into Python configuration remains future work.

## 1. Development environment

Create the shared Conda environment once:

```bash
cd ccp13-python
conda env create -f environment.yml
conda activate ccp13-dev
python -m pip install -e .
```

After pulling environment changes:

```bash
conda env update -n ccp13-dev -f environment.yml --prune
python -m pip install -e .
```

Verify the installation:

```bash
ccp13 --help
pytest -q
```

## 2. Build the legacy reference programs

Linux requires GCC, GNU Fortran, Make, CMake, and a termcap-compatible library.
The build script copies the required source into the ignored `build/` directory;
it does not compile inside the historical source directories.

```bash
cd ccp13-python
./scripts/build_legacy.sh
./scripts/smoke_legacy.sh
```

The resulting executables are:

```text
build/legacy/bin/ftorec
build/legacy/bin/lsqint
build/legacy/bin/fdscale
build/legacy/bin/fd2bsl
```

Compiler output is under `build/legacy/logs/`. Compiler versions, flags, source
commit, FTOREC common-block evidence, and binary SHA-256 checksums are recorded
in `build/legacy/build-manifest.txt`.

The legacy FTOREC source contains both `/STREAM/` and `/STREAMS/` common blocks.
The build deliberately records rather than silently edits this defect. Reference
FTOREC results must therefore be checked for valid stream initialization before
being accepted as golden data.

## 3. Using the programs

### Legacy executables

The original programs read interactive keyword streams. Existing command files
can be redirected directly:

```bash
build/legacy/bin/ftorec < examples/legacy-ftorec.in
```

The Python CLI also supplies a developer convenience wrapper:

```bash
export CCP13_LEGACY_BIN="$PWD/build/legacy/bin"
ccp13 legacy ftorec examples/legacy-ftorec.in
```

Legacy input files and their keywords are documented in:

- `software/ftorec/readme.txt`
- `software/lsqint/readme.txt`
- `software/fdscale/readme.txt`

FD2BSL is built with FDSCALE and accepts `FILE`, `PIXELS`, `RASTERS`,
`RESOLUTION`, `SIGMA`, `ESD`, `LIMITS`, and `RUN`.

### Python CLI

The commands use TOML configuration rather than prompts:

```bash
ccp13 ftorec --config examples/ftorec.toml A01000.IMG A02000.RZ1
ccp13 lsqint --config examples/lsqint.toml A02000.RZ1 integrated.int
ccp13 fdscale --config examples/fdscale.toml integrated-1.int integrated-2.int \
  --output merged.int
ccp13 fd2bsl --config examples/fd2bsl.toml merged.int A03000.BSL
```

FDSCALE writes a JSON scale report beside its output. LSQINT writes its log,
calculated image, and background beside the intensity output.

### Convert TIFF images to BSL

The TIFF converter accepts a grayscale `.tif`/`.tiff` image or image stack and
writes a BSL ASCII header plus its associated float32 binary file:

```bash
python scripts/tif_to_bsl.py detector.tif A01000.IMG
```

For the output header `A01000.IMG`, the default BSL binary name is
`A01001.IMG`. Multi-page or volume TIFF series become BSL frames. TIFF sample
values are preserved when converted to float32; RGB, palette, and other
multi-sample images must first be converted to grayscale.

Use `--series N` to select a TIFF series, `--title1` and `--title2` to set the
two BSL title lines, and `--byte-order big` when a big-endian binary is needed:

```bash
python scripts/tif_to_bsl.py detector.tiff A01000.IMG \
  --series 0 \
  --title1 "Detector image" \
  --title2 "Sample 42" \
  --byte-order little
```

Run `python scripts/tif_to_bsl.py --help` for the complete command reference.

### Python API

```python
from ccp13 import FTORECConfig, ftorec
from ccp13.io import read_bsl, write_bsl

detector = read_bsl("A01000.IMG")
result = ftorec(
    detector,
    FTORECConfig(
        distance=6000.0,
        centre_x=242.5,
        centre_y=251.0,
        wavelength=1.488,
        d_min=0.0005,
        d_max=0.014,
    ),
)
write_bsl("A02000.RZ1", result.reciprocal)
```

The stable public functions are `ftorec`, `lsqint`, `fdscale`, and `fd2bsl`.
Their inputs and results are typed dataclasses.

## 4. Prepare synthetic tests

Generate a small ring image and compatible intensity table:

```bash
cd ccp13-python
python scripts/generate_synthetic_cases.py --output build/synthetic
```

The generated BSL header is `build/synthetic/A01000.IMG`; its associated binary
is created beside it. Synthetic data are deterministic and redistributable.

For a real test, copy a complete BSL header plus every binary file named by the
header into `tests/data/private/`. That directory is ignored intentionally.
Record:

1. detector distance, wavelength, beam centre, pixel ratio, and rotations;
2. the exact FTOREC command stream;
3. LSQINT cell, space group, profile, background, and fitting options;
4. expected FDSCALE grouping and FD2BSL radius/layer limits.

Do not publish experimental data until its redistribution permission is known.

## 5. Compare legacy and Python output

Normal tests:

```bash
pytest -q
```

Tests that require built Fortran executables:

```bash
CCP13_LEGACY_BIN="$PWD/build/legacy/bin" pytest -m reference
```

Compare any two BSL outputs:

```bash
python scripts/compare_reference.py \
  --kind bsl \
  --reference path/to/fortran/header \
  --python path/to/python/header
```

Compare LSQINT/FDSCALE intensity tables:

```bash
python scripts/compare_reference.py \
  --kind intensity \
  --reference path/to/fortran.int \
  --python path/to/python.int
```

Reports are written to `comparison-reports/comparison.json` and
`comparison-reports/comparison.md`. Use `--report-dir` to change the location.
For registered cases under `build/reference-cases/`, run:

```bash
python scripts/compare_reference.py --case all
```

Acceptance tolerances are:

| Output | Relative | Absolute |
|---|---:|---:|
| FTOREC and FD2BSL float32 arrays | `5e-5` | `1e-6` |
| FDSCALE numeric columns | `5e-5` | `1e-7` |
| Iterative LSQINT results | `1e-4` | `1e-6` |

Dimensions, masks, reflection indices, selection, and metadata must agree
exactly. A tolerance failure is a validation failure until explained; do not
simply increase tolerances.

## 6. Quality and release checks

```bash
ruff check src tests scripts
mypy src/ccp13
pytest --cov=ccp13 --cov-report=term-missing
python -m build
twine check dist/*
```

The PyPI distribution name is `ccp13-fibre`, and the Python import namespace is
`ccp13`. Public release still requires package-name/owner confirmation,
scientific review, a changelog, citation metadata, and at least one licensed
real-data validation case.
