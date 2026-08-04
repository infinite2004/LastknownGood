#!/usr/bin/env bash
# Shared helpers for the LastKnownGood scripts. Sourced, never executed.
#
# Every script needs the same three things: the repository root, a consistent
# way to report progress and fail loudly, and one definition of "the Python we
# are pinned to". Duplicating those across six scripts is how they drift apart.

# shellcheck disable=SC2034  # consumers use these
LKG_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LKG_BACKEND="$LKG_ROOT/apps/backend"
LKG_DESKTOP="$LKG_ROOT/apps/desktop"
LKG_TAURI="$LKG_DESKTOP/src-tauri"
LKG_VENV="$LKG_ROOT/.venv"

if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
  _c_blue=$'\033[1;34m'; _c_green=$'\033[1;32m'; _c_red=$'\033[1;31m'
  _c_yellow=$'\033[1;33m'; _c_reset=$'\033[0m'
else
  _c_blue=""; _c_green=""; _c_red=""; _c_yellow=""; _c_reset=""
fi

step() { printf '%s==>%s %s\n' "$_c_blue" "$_c_reset" "$*"; }
ok()   { printf '%s  ok%s %s\n' "$_c_green" "$_c_reset" "$*"; }
warn() { printf '%swarn%s %s\n' "$_c_yellow" "$_c_reset" "$*" >&2; }
die()  { printf '%serror%s %s\n' "$_c_red" "$_c_reset" "$*" >&2; exit 1; }

# The single source of truth for the pinned interpreter version.
lkg_required_python() {
  tr -d '[:space:]' < "$LKG_ROOT/.python-version"
}

# Locate an interpreter matching .python-version. Checked in order of
# specificity so a developer's pyenv/asdf shim wins over a bare `python3`.
lkg_find_python() {
  local want major minor candidate
  want="$(lkg_required_python)"
  major="${want%%.*}"
  minor="${want#*.}"

  for candidate in \
    "${LKG_PYTHON:-}" \
    "python${want}" \
    "/opt/homebrew/bin/python${want}" \
    "/usr/local/bin/python${want}" \
    "python${major}" \
    python3; do
    [ -n "$candidate" ] || continue
    command -v "$candidate" >/dev/null 2>&1 || continue
    if "$candidate" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == ($major, $minor) else 1)" 2>/dev/null; then
      command -v "$candidate"
      return 0
    fi
  done
  return 1
}

lkg_require_venv() {
  [ -x "$LKG_VENV/bin/python" ] || die "No virtualenv at $LKG_VENV. Run scripts/setup.sh first."
  local want actual
  want="$(lkg_required_python)"
  actual="$("$LKG_VENV/bin/python" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
  [ "$actual" = "$want" ] || die "The virtualenv is Python $actual but this project is pinned to $want. Re-run scripts/setup.sh."
}

lkg_require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "${2:-$1 is required but was not found on PATH.}"
}
