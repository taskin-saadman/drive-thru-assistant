#!/usr/bin/env bash
# Stop hook: run the full pytest suite once when Claude finishes responding.
# On failure, block the stop (exit 2) so Claude sees the failures and fixes them.
# If this stop was already triggered by this hook (stop_hook_active), report
# failures to the user but never block again, so Claude cannot loop forever.
set -u

cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}" || exit 0

# jq reads stop_hook_active, the loop guard; without it the guard would
# always read false and the hook could block every stop. Never block then.
if ! command -v jq >/dev/null 2>&1; then
  printf '%s\n' '{"systemMessage": "Stop hook: jq is not installed; tests were not run."}'
  exit 0
fi

stop_hook_active=$(jq -r '.stop_hook_active // false' 2>/dev/null || echo false)

# Nothing to run until the test suite exists (milestone M0 creates it).
[ -d tests ] || exit 0

if ! command -v uv >/dev/null 2>&1; then
  jq -n '{systemMessage: "Stop hook: uv is not installed; tests were not run."}'
  exit 0
fi

# --locked: fail (like CI) if uv.lock is out of date with pyproject.toml.
output=$(uv run --locked pytest -q 2>&1)
status=$?

if [ "$status" -eq 0 ]; then
  exit 0
fi

summary=$(printf '%s\n' "$output" | tail -n 60)

if [ "$stop_hook_active" = "true" ]; then
  jq -n --arg s "$(printf '%s\n' "$summary" | tail -n 1)" \
    '{systemMessage: ("Stop hook: pytest still failing: " + $s)}'
  exit 0
fi

printf 'pytest failed (exit %s). Fix the failures before finishing:\n%s\n' "$status" "$summary" >&2
exit 2
