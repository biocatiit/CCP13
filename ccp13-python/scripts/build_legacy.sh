#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PY_ROOT=$(cd "${SCRIPT_DIR}/.." && pwd)
REPO_ROOT=$(cd "${PY_ROOT}/.." && pwd)
BUILD_ROOT="${PY_ROOT}/build"
SOURCE_COPY="${BUILD_ROOT}/legacy-src"
BIN_DIR="${BUILD_ROOT}/legacy/bin"
LOG_DIR="${BUILD_ROOT}/legacy/logs"

FC=${FC:-gfortran}
CC=${CC:-gcc}
FFLAGS=${FFLAGS:--O2 -std=legacy -fallow-argument-mismatch}

cmake -E remove_directory "${SOURCE_COPY}"
cmake -E make_directory "${SOURCE_COPY}/software"
cmake -E make_directory "${BIN_DIR}"
cmake -E make_directory "${LOG_DIR}"

for component in libs ftorec lsqint fdscale; do
  cmake -E copy_directory \
    "${REPO_ROOT}/software/${component}" \
    "${SOURCE_COPY}/software/${component}"
done

{
  echo "CCP13 legacy reference build"
  echo "source_commit=$(git -C "${REPO_ROOT}" rev-parse HEAD)"
  echo "cc=$("${CC}" --version | head -n 1)"
  echo "fc=$("${FC}" --version | head -n 1)"
  echo "fflags=${FFLAGS}"
  echo "stream_common_blocks:"
  grep -R "COMMON /STREAM" "${REPO_ROOT}/software/ftorec"/*.f || true
} > "${BUILD_ROOT}/legacy/build-manifest.txt"

make -C "${SOURCE_COPY}/software/libs" -f make.linux \
  FC="${FC}" CC="${CC}" FFLAGS="${FFLAGS}" SYS=. all \
  >"${LOG_DIR}/libs.log" 2>&1

for component in ftorec lsqint fdscale; do
  make -C "${SOURCE_COPY}/software/${component}" -f make.linux \
    FC="${FC}" FCOMP="${FFLAGS}" FLINK="" all \
    >"${LOG_DIR}/${component}.log" 2>&1
done

cmake -E copy "${SOURCE_COPY}/software/ftorec/ftorec" "${BIN_DIR}/ftorec"
cmake -E copy "${SOURCE_COPY}/software/lsqint/lsqint_aug02" "${BIN_DIR}/lsqint"
cmake -E copy "${SOURCE_COPY}/software/fdscale/fdscale" "${BIN_DIR}/fdscale"
cmake -E copy "${SOURCE_COPY}/software/fdscale/fd2bsl" "${BIN_DIR}/fd2bsl"

for executable in ftorec lsqint fdscale fd2bsl; do
  test -x "${BIN_DIR}/${executable}"
  sha256sum "${BIN_DIR}/${executable}" >> "${BUILD_ROOT}/legacy/build-manifest.txt"
done

echo "Legacy binaries built in ${BIN_DIR}"

