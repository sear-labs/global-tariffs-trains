#!/usr/bin/env bash
# Copy the COMMITTED file, not a Windows working copy: that may have CRLF endings, which both bash
# and the linter reject.   git -C <code-standard> show HEAD:templates/check-clean.sh > scripts/check-clean.sh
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
#   4. Lints with the repo's own ruff rule set (a `select =` line), or with real errors only
#      (E4,E7,E9,F) if it names none. Errors already at the merge-base with the base branch
#      (LINT_BASE, else origin/main, origin/master, main, master) do not fail the check; new
#      (file, rule) pairs do, and are printed. A ruff error (exit 2, e.g. a bad config) always fails.
#   5. Prints one line to paste into the pull request.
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
# Ruff's default rule set grew sharply in 0.17 (S, BLE, SIM, I and more), so "ruff clean" with no
# config now means far more than "no real errors", and every legacy repository fails on lint debt
# it did not add. A repository with its own ruff config gets exactly that config; one without
# gets the long-standing default: syntax errors, undefined names, unused imports.
ruff_args=(check .)
if ! grep -Eqs '^[[:space:]]*select[[:space:]]*=' ruff.toml .ruff.toml pyproject.toml; then
  ruff_args+=(--select "E4,E7,E9,F")
fi
# One line per error, as "path CODE", sorted: the same error on another line still matches.
list_ruff() { ruff "${ruff_args[@]}" --quiet --output-format concise 2>/dev/null \
  | sed -nE 's/^(.*):[0-9]+:[0-9]+: ([A-Za-z0-9-]+).*/\1 \2/p' | LC_ALL=C sort || true; }
lint_base="${LINT_BASE:-}"
if [ -z "$lint_base" ]; then
  for b in origin/main origin/master main master; do
    git -C "$root" rev-parse --verify --quiet "$b^{commit}" >/dev/null && { lint_base=$b; break; }
  done
fi
lint_msg=""
if command -v ruff >/dev/null 2>&1; then
  ruff "${ruff_args[@]}" --statistics || lint_rc=$?
  # Exit 1 = rule violations. Exit 2 = ruff itself failed (bad config): never compare that away.
  if [ "$lint_rc" -eq 1 ] && [ -n "$lint_base" ]; then
    git clone --quiet --local --no-hardlinks "$root" "$tmp/base"
    git -C "$tmp/base" checkout --quiet "$(git -C "$root" merge-base HEAD "$lint_base")"
    # Same rules on both sides: lint the base with THIS commit's ruff config.
    for f in ruff.toml .ruff.toml pyproject.toml; do
      rm -f "$tmp/base/$f"; [ -f "$f" ] && cp "$f" "$tmp/base/$f"
    done
    list_ruff > "$tmp/new.txt"; (cd "$tmp/base" && list_ruff) > "$tmp/old.txt"
    added=$(comm -23 "$tmp/new.txt" "$tmp/old.txt" | wc -l | tr -d ' ')
    total=$(wc -l < "$tmp/new.txt" | tr -d ' ')
    if [ "$added" -eq 0 ]; then lint_rc=0; lint_msg="ruff: no new errors ($total already at merge-base with $lint_base)"
    else echo "New lint errors (file, rule):"; comm -23 "$tmp/new.txt" "$tmp/old.txt"
      lint_msg="ruff FAILED ($added new of $total; base $lint_base)"; fi
  elif [ "$lint_rc" -eq 1 ]; then lint_msg="ruff FAILED (no base branch to compare; set LINT_BASE)"
  elif [ "$lint_rc" -gt 1 ]; then lint_msg="ruff FAILED (ruff error, exit $lint_rc)"; fi
else lint_rc=-1; fi
secs=$(( $(date +%s) - start ))

result="PASS"; { [ "$test_rc" -ne 0 ] && [ "$test_rc" -ne 5 ]; } && result="FAIL"
[ "$lint_rc" -gt 0 ] && result="FAIL"
case "$lint_rc" in 0) lint_txt="ruff clean" ;; -1) lint_txt="ruff not installed" ;; *) lint_txt="ruff FAILED" ;; esac
[ -n "$lint_msg" ] && lint_txt="$lint_msg"
note=""; [ "$dirty" != 0 ] && note=" (working copy had $dirty uncommitted change(s), not checked)"

echo
echo "Clean check: $result on $sha, fresh clone, $( [ "$fresh_env" = 1 ] && echo 'fresh venv' || echo 'existing env' ), '$test_cmd' exit $test_rc, $lint_txt, ${secs}s$note"
[ "$result" = PASS ]
