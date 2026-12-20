# DEVLOG

## M0: repo setup (2026-12-21)

- Python 3.14 pinned in `.python-version`; dependencies managed with `uv`
  (`pyproject.toml`, committed `uv.lock`, `uv_build` backend) per D10.
  Only dev dependency: pytest.
- Empty `src/drivethru/` package; subpackages come with the milestones
  that need them.
- `tests/test_package.py` smoke test checks the package installs from the
  src layout.
- GitHub Actions runs `uv sync --locked` and `uv run --locked pytest` on
  every push and pull request.
- Claude Code Stop hook (`.claude/hooks/run-tests.sh`) runs the suite when
  Claude finishes a response and blocks once on failure.
