#!/usr/bin/env bash
# Copy the COMMITTED file, not a Windows working copy, which may have CRLF endings that bash and
# shellcheck reject:   git -C <code-standard> show HEAD:templates/check-clean.sh > scripts/check-clean.sh
# and add `*.sh text eol=lf` to the repo's .gitattributes so its own checkouts keep LF.
#
# The clean check for a PRIVATE repository (code standard, Part 1
# rule 6): the organisation does not pay for Actions minutes, so CI does not run on private repos.
#
# What it does, and why it is cheap:
#   1. Clones the COMMITTED state of this repository into a temporary folder. `git clone --local`
#      shares objects on disk, so this takes seconds. A file the code reads but nobody committed
#      fails here, which is the point: that is the failure a laptop never shows.
#   2. Runs the FAST tests there with the Python environment you already have active. Rebuild the
#      environment only when environment.yml / requirements change (pass --fresh-env to do so).
#      --fresh-env is also the only test that the declared packages are complete in a repository
#      that will never be public (CI never runs there): use it before a submission or a hand-off.
#      A repository going public does not need it: CI runs once it is public, and Part 5 waits
#      for that run to pass before tagging a release.
#   3. Skips tests marked `slow` (solver runs, long simulations). Register the marker once in
#      pyproject.toml:   [tool.pytest.ini_options] markers = ["slow: solver or long runs"]
#      If the repo has a pytest.ini, register it there instead (markers = slow: solver or long
#      runs): pytest reads pytest.ini first and then ignores pyproject.toml entirely.
#      Heavy runs are recorded by their run logs, not by this check.
#   4. Prints one line to paste into the pull request.
#
# Usage:   bash scripts/check-clean.sh            # fast tests + lint on HEAD
#          bash scripts/check-clean.sh --fresh-env # also build a new venv from requirements
#          TEST_CMD="pytest -q tests/smoke" bash scripts/check-clean.sh   # override the test command
#
# Run it once before a pull request is opened or updated, not on every push.

set -euo pipefail

fresh_env=0
[ "${1:-}" = "--fresh-env" ] && fresh_env=1

root="$(git rev-parse --show-toplevel)"
sha="$(git -C "$root" rev-parse --short HEAD)"
dirty="$(git -C "$root" status --porcelain --untracked-files=no | wc -l | tr -d ' ')"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

git clone --quiet --local --no-hardlinks "$root" "$tmp/repo"
cd "$tmp/repo"

if [ "$fresh_env" = 1 ]; then
  python -m venv "$tmp/venv"
  # shellcheck disable=SC1091
  . "$tmp/venv/bin/activate" 2>/dev/null || . "$tmp/venv/Scripts/activate"
  python -m pip install --quiet --upgrade pip
  if [ -f pyproject.toml ]; then pip install --quiet -e ".[dev]" || pip install --quiet -e .; fi
  if [ -f requirements.txt ]; then pip install --quiet -r requirements.txt; fi
else
  # Use the active environment, but import THIS clone's code, not the working copy's.
  export PYTHONPATH="$tmp/repo/src:$tmp/repo${PYTHONPATH:+:$PYTHONPATH}"
fi

test_cmd="${TEST_CMD:-python -m pytest -q -m \"not slow\"}"
start=$(date +%s)
test_rc=0; eval "$test_cmd" || test_rc=$?
lint_rc=0
if command -v ruff >/dev/null 2>&1; then ruff check . || lint_rc=$?; else lint_rc=-1; fi
secs=$(( $(date +%s) - start ))

result="PASS"; { [ "$test_rc" -ne 0 ] && [ "$test_rc" -ne 5 ]; } && result="FAIL"
[ "$lint_rc" -gt 0 ] && result="FAIL"
case "$lint_rc" in 0) lint_txt="ruff clean" ;; -1) lint_txt="ruff not installed" ;; *) lint_txt="ruff FAILED" ;; esac
note=""; [ "$dirty" != 0 ] && note=" (working copy had $dirty uncommitted change(s), not checked)"

echo
echo "Clean check: $result on $sha, fresh clone, $( [ "$fresh_env" = 1 ] && echo 'fresh venv' || echo 'existing env' ), '$test_cmd' exit $test_rc, $lint_txt, ${secs}s$note"
[ "$result" = PASS ]
