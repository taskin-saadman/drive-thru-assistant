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

## M1: LLM client (2026-12-21)

- `src/drivethru/llm/`: backend-neutral types (`Message`, `ToolSpec`,
  `ToolCall`, `ChatResponse`), the `LLMClient` protocol and a single
  `LLMError` type, so the v0.2 llama.cpp adapter can replace Ollama
  without touching callers.
- `OllamaClient` calls `/api/chat` without streaming and with
  `think: false` hard-coded (D9), defaulting to `qwen3.5:4b`. Tool-call
  arguments are turned into dicts. Connection, timeout, missing-model
  and HTTP errors become `LLMError` with an `ollama serve` /
  `ollama pull` hint.
- Added httpx, the first runtime dependency.
- `uv run python -m drivethru.llm` sends a demo `add_item` tool and
  exits 0 when the model returns a tool call (M1 done criterion; it
  returned `add_item(fries, large, 2)` locally).
- Tests: offline adapter tests use `httpx.MockTransport`. A live test
  marked `ollama` is deselected by default; run it with
  `uv run pytest -m ollama`.
- Noted for later: the model loads 39% on CPU / 61% on GPU on the 4 GB
  card (4096 context). Latency is out of scope for v0.1.0.
