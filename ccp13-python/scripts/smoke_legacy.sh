#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
BIN_DIR="${SCRIPT_DIR}/../build/legacy/bin"

for executable in ftorec lsqint fdscale fd2bsl; do
  test -x "${BIN_DIR}/${executable}"
  # EOF is a supported user-stop path. A crash or timeout is not.
  status=0
  timeout 5 "${BIN_DIR}/${executable}" </dev/null >/dev/null 2>&1 || status=$?
  if [[ "${status}" -eq 124 || "${status}" -ge 128 ]]; then
    echo "${executable} smoke test failed with status ${status}" >&2
    exit 1
  fi
done

echo "All legacy executables passed EOF smoke tests."

