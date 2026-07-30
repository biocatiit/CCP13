# Converted CCP13 modules: purpose and usage

This is the single user guide for all applications currently converted to
Python: **FTOREC**, **LSQINT**, **FDSCALE**, and **FD2BSL**. It explains what
each application does and how to run either the compiled legacy executable or
the Python command-line interface (CLI).

The normal processing order is:

```text
detector image (BSL)
        |
      FTOREC       detector coordinates -> reciprocal-space image
        |
      LSQINT       reciprocal-space image -> integrated intensities
        |
      FDSCALE      scale and optionally merge intensity files
        |
      FD2BSL       intensity file -> layer-line BSL image
```

The Python ports are functional and tested, but scientific validation against
the legacy programs is still in progress. In particular, strict numerical
parity is not yet claimed for FTOREC, and the Python LSQINT port requires an
explicit list of reflections instead of generating them from a space group.
See `PORTING_STATUS.md` for the current limitations.

## Set up the two ways of running a module

All commands below start in the `ccp13-python` directory:

```bash
cd ccp13-python
```

### Python CLI

Create the environment, install the package, and check that the `ccp13`
command is available:

```bash
conda env create -f environment.yml
conda activate ccp13-dev
python -m pip install -e .
ccp13 --help
```

After the first installation, activate the environment with
`conda activate ccp13-dev` before using the CLI. Every Python module reads its
options from a TOML file. The example configurations are under `examples/`.

### Compiled legacy executables

Build all four reference executables:

```bash
./scripts/build_legacy.sh
./scripts/smoke_legacy.sh
```

The compiled files are:

```text
build/legacy/bin/ftorec
build/legacy/bin/lsqint
build/legacy/bin/fdscale
build/legacy/bin/fd2bsl
```

The legacy programs are interactive. To make a run repeatable, put all answers
and keywords in a command file and redirect that file to the executable:

```bash
build/legacy/bin/PROGRAM < COMMAND_FILE
```

The same command file can be passed through the Python convenience wrapper:

```bash
export CCP13_LEGACY_BIN="$PWD/build/legacy/bin"
ccp13 legacy PROGRAM COMMAND_FILE
```

`PROGRAM` is `ftorec`, `lsqint`, `fdscale`, or `fd2bsl`. The wrapper still runs
the compiled program; it does not translate legacy keywords into Python
options. Paths mentioned inside a command file are resolved from the current
working directory.

## Data files used by the modules

### BSL image

A BSL image consists of an ASCII header and one or more float32 binary files
named by that header. Copy or move the header and its binaries together. For
example, `A01000.IMG` may refer to the binary `A01001.IMG`; both are needed.
FTOREC reads a detector BSL image, LSQINT reads a reciprocal-space BSL image,
and FD2BSL writes a BSL image.

### Integrated-intensity table

LSQINT and FDSCALE use a text table with seven columns:

```text
h  k  layer  reciprocal-radius  multiplicity  intensity  sigma
```

The file begins with `BRAGG` or `CONTINUOUS` and may also contain `CELL` and
`DELTA` metadata lines. LSQINT writes this format, FDSCALE reads and writes it,
and FD2BSL reads it.

## FTOREC

### What it is

FTOREC transforms a flat detector image into reciprocal space. It calculates
the reciprocal coordinates of detector pixels using the specimen-to-detector
distance, beam centre, wavelength, detector geometry, and optional rotations.
It can create either a Cartesian `(R,Z)` image or a polar `(d*,sigma)` image.

Use FTOREC first when the input is a raw detector BSL image and LSQINT needs a
regular reciprocal-space image.

### Python CLI usage

The bundled `examples/ftorec.toml` contains:

```toml
[ftorec]
distance = 6000.0
centre_x = 32.5
centre_y = 32.5
wavelength = 1.488
bins_r = 64
bins_z = 64
coordinate_mode = "cartesian"
mapping_mode = "average"
d_min = 0.0005
d_max = 0.014
```

Run it with:

```bash
ccp13 ftorec --config examples/ftorec.toml \
  build/synthetic/A01000.IMG output/A02000.RZ1
```

Syntax:

```text
ccp13 ftorec --config CONFIG.toml INPUT_BSL_HEADER OUTPUT_BSL_HEADER
```

Important options are:

| TOML option | Meaning |
|---|---|
| `distance` | Required specimen-to-detector distance; must use the same length unit as detector pixel coordinates |
| `centre_x`, `centre_y` | Direct-beam centre in detector pixel coordinates |
| `wavelength` | Radiation wavelength |
| `bins_r`, `bins_z` | Number of output columns and rows |
| `coordinate_mode` | `"cartesian"` for `(R,Z)` or `"polar"` for `(d*,sigma)` |
| `mapping_mode` | `"average"` to average detector pixels into bins or `"interpolate"` for linear interpolation |
| `d_min`, `d_max` | Accepted reciprocal-resolution range |
| `r_min`, `z_min` | Minimum Cartesian output coordinates; negative values preserve signed sides |
| `step_r`, `step_z` | Optional Cartesian output spacing |
| `sigma_min`, `sigma_max` | Polar angular range in degrees |
| `pixel_ratio` | Detector horizontal-to-vertical pixel-size ratio |
| `tilt`, `rotation_x`, `rotation_y`, `rotation_z` | Geometry corrections in degrees |
| `backstop_r`, `backstop_z` | Reciprocal-space backstop exclusion |
| `maximum` | Reject detector values above this value |
| `output_standard_deviation` | Also write a standard-deviation BSL image |
| `emulsion_absorption`, `base_absorption`, `paper_absorption` | Optional film absorption corrections |
| `preceding_films`, `preceding_papers` | Material preceding the current film |

The primary result is the requested BSL header and its binary file. When
`output_standard_deviation = true`, an output named from the header stem with
`-sd` appended is also written. For example, `A02000.RZ1` produces
`A02000-sd.RZ1`.

### Compiled executable usage

A ready-to-edit command stream is provided in
`examples/legacy-ftorec.in`. Run it with:

```bash
build/legacy/bin/ftorec < examples/legacy-ftorec.in
```

or:

```bash
ccp13 legacy ftorec examples/legacy-ftorec.in
```

The command stream sets Cartesian/average mapping, wavelength, resolution
limits, beam centre, distance, bin counts, and then supplies the input and
output BSL names after `RUN`. Edit those values for the experiment. The full
legacy keyword reference is in `../software/ftorec/readme.txt`.

## LSQINT

### What it is

LSQINT integrates overlapping fibre-diffraction peaks. It builds normalized
profiles at predicted reflection positions and fits their intensities to the
reciprocal-space pixels. It supports Bragg or continuous layer-line data,
several background models, least-squares or maximum-entropy fitting, optional
nonnegative intensities, an optional sigma image, and limited profile-width
refinement.

Use LSQINT after FTOREC. Its main output is the seven-column integrated-
intensity table consumed by FDSCALE or FD2BSL.

The current Python port does **not** generate reflections from a cell and space
group. Every reflection to fit must be listed in the TOML file. This differs
from the compiled LSQINT program, which includes the legacy DRAGON reflection
generator.

### Python CLI usage

A minimal configuration has this form:

```toml
[lsqint]
mode = "bragg"
cell = [413.87, 413.87, 408.16, 90.0, 90.0, 120.0]
radial_width = 1.5
axial_width = 1.5
background = "none"
solver = "least_squares"
nonnegative = true

[[lsqint.reflections]]
h = 1
k = 0
layer = 2
radius = 0.004
multiplicity = 1
```

Add one `[[lsqint.reflections]]` table for every predicted reflection, then
run:

```bash
ccp13 lsqint --config examples/lsqint.toml \
  INPUT.RZ1 integrated.int
```

For each reflection, `radius` is its horizontal reciprocal-space coordinate
and `layer` is its vertical coordinate. LSQINT uses the `x_min`, `x_step`,
`y_min`, and `y_step` metadata written in the BSL header by FTOREC to place it
on the pixel grid. A reflection outside that grid is excluded, so the list must
use coordinates consistent with the input image.

If FTOREC produced a matching standard-deviation image, use it as pixel
weights:

```bash
ccp13 lsqint --config examples/lsqint.toml \
  --sigma INPUT-SD.RZ1 INPUT.RZ1 integrated.int
```

Syntax:

```text
ccp13 lsqint --config CONFIG.toml [--sigma SIGMA_BSL] \
  INPUT_BSL_HEADER OUTPUT_INTENSITY_FILE
```

Important options are:

| TOML option | Meaning |
|---|---|
| `mode` | `"bragg"` or `"continuous"` |
| `cell` | Bragg cell as 3 or 6 values, or one axial repeat for continuous data |
| `reflections` | Explicit `h`, `k`, `layer`, `radius`, and optional `multiplicity` entries |
| `radius_min`, `radius_max` | Optional reflection-radius selection |
| `layer_min`, `layer_max` | Optional layer selection |
| `radial_width`, `axial_width` | Initial peak-profile widths in pixels |
| `profile_shape` | Profile-shape exponent |
| `background` | `"none"`, `"window"`, `"roving"`, `"lfit"`, `"inclined"`, `"global"`, or `"csym"` |
| `background_window` | Two integers giving the radial and axial half-widths |
| `background_passes` | Number of background passes |
| `solver` | `"least_squares"` or `"maximum_entropy"` |
| `maximum_entropy_iterations` | Maximum iterations for maximum entropy |
| `nonnegative` | Constrain the least-squares solution to nonnegative values |
| `set_negative_zero` | Clamp negative fitted intensities to zero after fitting |
| `calculate_image` | Write a calculated BSL image when true |
| `refine` | Refine the radial and axial profile widths |
| `refinement_iterations`, `refinement_tolerance` | Refinement controls |
| `delta_r` | Continuous-data radial sampling interval stored in the output |

LSQINT writes:

- the requested intensity file;
- `OUTPUT.log`, containing the fit summary;
- `OUTPUT.CAL`, when `calculate_image = true`;
- `OUTPUT.BAK`, containing the fitted or estimated background.

Here `OUTPUT` is the intensity filename with its suffix replaced. For
`integrated.int`, the extra files are `integrated.log`, `integrated.CAL`, and
`integrated.BAK`.

### Compiled executable usage

Create a legacy command stream containing the input BSL header and frame
selection, optional sigma BSL and selection, LSQINT keywords, and output names.
Then run:

```bash
build/legacy/bin/lsqint < my-lsqint.in
```

or:

```bash
ccp13 legacy lsqint my-lsqint.in
```

The compiled program supports `BRAGG`/`CONTINUOUS`, `CELL`, `SPACEGROUP`,
`LIMITS`, `BACKGROUND`, `SPREAD`, `REFINE`, `MAXENT`, and `RUN`, among other
keywords. Its exact prompt order and a complete command-file example are in
`../software/lsqint/readme.txt`. A legacy command stream cannot be reused as a
Python TOML configuration because reflection generation and several fitting
rules differ between the implementations.

## FDSCALE

### What it is

FDSCALE places two or more compatible integrated-intensity datasets on a common
scale. It can fit scale factors from common reflections, compare intensity sums
in resolution bins (including a relative temperature factor when possible), or
calculate `Rsym`. It can keep the scaled datasets separate or merge matching
reflections with inverse-variance weights.

Use it after LSQINT when several films, exposures, or measurements need to be
combined.

### Python CLI usage

The bundled `examples/fdscale.toml` contains:

```toml
[fdscale]
method = "common"
bins = 1
sigma_scale = 3.0
sigma_output = 1.5
merge = true
```

Run it with two or more intensity files:

```bash
ccp13 fdscale --config examples/fdscale.toml \
  integrated-1.int integrated-2.int \
  --output merged.int
```

Syntax:

```text
ccp13 fdscale --config CONFIG.toml INPUT.int [INPUT.int ...] \
  --output OUTPUT.int
```

Options are:

| TOML option | Meaning |
|---|---|
| `method` | `"common"`, `"sums"`, or `"rsym"` |
| `bins` | Number of resolution bins for `"sums"`; 1 to 20 |
| `resolution_min`, `resolution_max` | Reciprocal-resolution selection |
| `sigma_scale` | Minimum `I/sigma(I)` used to calculate scaling |
| `sigma_output` | Output cutoff retained for legacy compatibility |
| `merge` | Merge matching reflections into one table when true |

With `merge = true`, the requested output is the merged intensity table. With
`merge = false`, the CLI writes one table per input by adding `-1`, `-2`, and
so on to the requested output stem. For example, `scaled.int` produces
`scaled-1.int` and `scaled-2.int`.

The CLI always writes a JSON report beside the requested output. For
`merged.int`, it is `merged.int.json` and contains scale factors, temperature
factors, their estimated errors, and `Rsym` when calculated.

### Compiled executable usage

A ready-to-edit stream is in `examples/legacy-fdscale.in`:

```bash
build/legacy/bin/fdscale < examples/legacy-fdscale.in
```

or:

```bash
ccp13 legacy fdscale examples/legacy-fdscale.in
```

After the `FILES` keyword, list the intensity filenames in measurement order
and terminate the list with a blank line. The stream then selects optional
merging and sigma cutoffs before `RUN`. Available legacy keywords are `SUMS`,
`COMMON`, `RSYM`, `FILES`, `BINS`, `RESOLUTION`, `SIGMA`, `MERGE`, and `RUN`;
see `../software/fdscale/readme.txt`.

## FD2BSL

### What it is

FD2BSL converts a seven-column integrated-intensity table back into a BSL
layer-line image. It filters weak or out-of-range reflections, groups them by
layer, and interpolates intensity versus reciprocal radius onto a regular
horizontal grid. It can output either multiplicity-corrected intensity or an
estimated-standard-deviation image.

Use it for visualization or for a later tool that requires regularly sampled
BSL layer-line data.

### Python CLI usage

The bundled `examples/fd2bsl.toml` contains:

```toml
[fd2bsl]
pixels = 128
sigma_cutoff = 1.5
radius_min = 0.0
```

Run it with:

```bash
ccp13 fd2bsl --config examples/fd2bsl.toml \
  merged.int output/L01000.BSL
```

Syntax:

```text
ccp13 fd2bsl --config CONFIG.toml \
  INPUT_INTENSITY_FILE OUTPUT_BSL_HEADER
```

Options are:

| TOML option | Meaning |
|---|---|
| `pixels` | Samples across each output layer line; at least 2 |
| `rasters` | Optional maximum number of layer lines |
| `resolution_min`, `resolution_max` | Accepted total reciprocal-resolution range |
| `sigma_cutoff` | Require `I/sigma(I)` above this value |
| `output_sigma` | Output estimated standard deviations instead of intensities |
| `radius_min`, `radius_max` | Radial interpolation range |
| `tension` | Retained spline-control option; exact legacy tension-spline parity is not yet established |

The output is a BSL header and its associated float32 binary. Each raster is
one integer layer between the minimum and maximum layer present, subject to the
optional `rasters` limit. Regions without accepted data are zero.

### Compiled executable usage

A ready-to-edit stream is in `examples/legacy-fd2bsl.in`:

```bash
build/legacy/bin/fd2bsl < examples/legacy-fd2bsl.in
```

or:

```bash
ccp13 legacy fd2bsl examples/legacy-fd2bsl.in
```

The stream selects the input with `FILE`, sets `PIXELS`, `SIGMA`, and `LIMITS`,
then supplies the output BSL name and its two title lines after `RUN`. Other
legacy controls are `RASTERS`, `RESOLUTION`, and `ESD`.

## Complete Python pipeline example

Given a detector BSL image, appropriate TOML configurations, and explicit
LSQINT reflections:

```bash
mkdir -p output

ccp13 ftorec --config examples/ftorec.toml \
  detector/A01000.IMG output/A02000.RZ1

ccp13 lsqint --config my-lsqint.toml \
  output/A02000.RZ1 output/integrated-1.int

ccp13 fdscale --config examples/fdscale.toml \
  output/integrated-1.int output/integrated-2.int \
  --output output/merged.int

ccp13 fd2bsl --config examples/fd2bsl.toml \
  output/merged.int output/L01000.BSL
```

Use `ccp13 MODULE --help` to check positional arguments. Configuration errors
are printed as `ccp13: error: ...` and return exit status 2.

## Shared Python format module

The converted applications share `ccp13.io`; it is not a standalone compiled
application or CLI command. Python code can use it directly:

```python
from ccp13.io import (
    read_bsl,
    read_intensity,
    write_bsl,
    write_intensity,
)
```

`read_bsl`/`write_bsl` handle BSL headers and float32 binaries.
`read_intensity`/`write_intensity` handle the seven-column text format. The
public scientific functions are `ftorec`, `lsqint`, `fdscale`, and `fd2bsl`,
with typed configuration and result dataclasses available from `ccp13`.
