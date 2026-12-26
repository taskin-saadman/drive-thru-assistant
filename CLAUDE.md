# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

M0 (repo setup), M1 (LLM client), M2 (menu and cart), M3 (retrieval) and M4 (agent loop) are done: `uv` tooling, CI, a Stop hook, `src/drivethru/llm/` (the `LLMClient` protocol, neutral message/tool types, and an httpx-based `OllamaClient`), `src/drivethru/menu/` and `src/drivethru/cart/`, `src/drivethru/retrieval/` (the `Retriever` protocol and a stdlib BM25 implementation), and `src/drivethru/agent/` (the turn loop and the code-enforced order phases). httpx is the only runtime dependency. The other subpackages are added by the milestone that needs them. Two docs govern all work:

- `docs/PLAN.md`: the source of truth for scope, decisions and milestones. If a task is not in it, it is out of scope.
- `DESIGN.md`: the UI design system (colours, typography, components, spacing). Read it before any frontend work and follow it exactly.

## Commands

The project uses `uv` with Python 3.14 (decision D10). Never use bare `pip` or `python`; go through `uv`.

```bash
uv sync                                          # create/update .venv from uv.lock
uv run pytest                                    # full test suite
uv run pytest tests/path/test_file.py::test_name # single test
uv run pytest -m ollama                          # opt-in live test against local Ollama
uv run python -m drivethru.llm                   # smoke: get a tool call from the D9 model
uv add <pkg>            # runtime dependency (ask first, per PLAN rule 5)
uv add --dev <pkg>      # dev-only dependency
```

`uv.lock` is committed; CI and the Stop hook use `--locked`, so update the lock (`uv add`/`uv lock`) whenever `pyproject.toml` changes. The build backend is `uv_build`, which expects the package at `src/drivethru/__init__.py`. The README (written in M7) documents setup with `uv`.

## What is being built

A local, voice-only drive-thru ordering web app (v0.1.0 is a skeleton prototype). The customer clicks "Start order" once, then everything is spoken: Silero VAD detects end of turn, faster-whisper transcribes (CPU), an agent uses retrieved menu items and tools to update the cart, and Piper speaks the reply (CPU). The LLM runs on the GPU via Ollama (later will transition to `llama.cpp` after prototyping is done). Zero paid APIs; it must run on one laptop with a 4GB-VRAM GPU and 16GB RAM.

## Planned architecture (`src/drivethru/`)

Per turn: audio → VAD endpoint → STT → `Retriever` returns top-k menu items → `LLMClient` (Ollama) with tools → cart update → reply text → TTS → audio. One turn at a time: the mic is closed while the agent speaks.

- `llm/`: `LLMClient` interface plus an Ollama adapter for `qwen3.5:4b`, always called with `think: false` (D9) (a llama.cpp adapter with grammar-constrained JSON comes in v0.2.0, so keep the interface backend-agnostic).
- `menu/`: menu loading and item model. Until open decisions D7/D8 (menu source and storage format) are made, use the hand-entered fixture `data/fixtures/menu_sample.json` (~15 items).
- `retrieval/`: `Retriever` interface plus a simple v0.1 implementation; only retrieved items are passed to the LLM.
- `cart/`: order state and the agent tools `search_menu`, `add_item`, `update_item`, `remove_item`, `get_order`. Line items, sizes, quantities, modifiers and totals are computed in code.
- `agent/`: the turn loop and the order-phase state machine (taking items → confirming end of items → final read-back → done).
- `voice/`: VAD, STT and TTS wrappers, usable standalone (M5 drives them from recorded WAVs).
- `web/`: FastAPI app, WebSocket mic streaming, static read-only frontend (order panel, captions, agent-state indicator).

The backend is authoritative for agent state (Idle, Listening, Thinking, Speaking, Done) and pushes changes over the WebSocket; the frontend never infers state itself.

## Invariants (enforced in code, not left to the LLM)

- Cart and totals live in code, not in the LLM context. The LLM never states prices; replies use values returned by cart and menu tools.
- The end-of-order check is mandatory: after each item ask "anything else?"; on "no", read back the full order and total and ask for confirmation; a correction reopens the order. The order never closes without this check.
- No text input, chat box or typed fallback anywhere in the UI. Text may be injected at the agent layer in tests only.
- McDonald's attribution appears only in `README.md`, never in the app UI, user-facing prompts or generated audio.

## Workflow rules (from `docs/PLAN.md` §8)

- One milestone (M0–M7) per branch, one PR into `main`. Use plan mode before writing code for a milestone and wait for approval.
- Branch names: `m<N>-<short-kebab-name>`, e.g. `m0-repo-setup`, `m1-llm-client`, `m2-menu-cart`.
- Stop and ask at any **Open** decision a milestone touches (D7, D8 before M2).
- Do not add dependencies, change the repo layout in `docs/PLAN.md` §7, or start out-of-scope work without asking.
- Run `uv run pytest` before every commit and keep CI green.
- A project Stop hook (`.claude/hooks/run-tests.sh`) runs `uv run --locked pytest` when Claude finishes a response; failures block the stop once so they get fixed. CI (`.github/workflows/tests.yml`) runs `uv sync --locked` and `uv run --locked pytest` on every push and pull request.
- When a milestone is done, append a summary of what changed to `DEVLOG.md`.
- After opening a milestone PR, run `/code-review medium <PR#> --comment` on it, fix the findings you agree with, and post a follow-up comment on the PR saying what was fixed and why.
- Each version ships as a GitHub release with a semver tag (`v0.1.0`, ...).
- After a PR is merged into `main`, update the GitHub wiki (`git@github.com:taskin-saadman/drive-thru-assistant.wiki.git`, a separate repo cloned outside this working tree): add or update the milestone's page (what was built, design decisions and why, how to verify, PR link), and keep `Home`, `Milestones`, `Architecture`, `Decisions` and `_Sidebar` current. Write in a professional, explanatory tone for someone new to the project. The wiki follows the same attribution rule as the app: no McDonald's mention outside `README.md`. Wiki diagrams are PlantUML, never ASCII: commit the `.puml` source next to the rendered SVG in the wiki's `images/` folder and embed the SVG. Render locally with the official PlantUML jar (`java -jar plantuml.jar -tsvg <file>.puml`; use `!pragma layout smetana` for diagrams that would need Graphviz), not a public rendering server, and use the `DESIGN.md` palette (accent `#FFBC0D` marks what is built).

## Commit messages

Format (Conventional Commits):

```
<type>(<scope>): <summary>

<body: what changed and why, wrapped at 72 columns>

Refs: M2, D8
```

- **type**: `feat` (new behaviour), `fix` (bug fix), `test`, `refactor` (no behaviour change), `docs` (PLAN, DESIGN, README, CLAUDE.md, DEVLOG), `build` (pyproject, uv.lock, dependencies), `ci` (workflows, hooks), `chore` (anything else).
- **scope**: the `src/drivethru/` module touched: `llm`, `menu`, `retrieval`, `cart`, `agent`, `voice`, `web`. Use `data` for fixtures, and leave out the scope for changes across the repo.
- **summary**: imperative mood, lowercase, no full stop, at most 72 characters ("add remove_item tool", not "Added remove_item tool.").
- **body**: optional for small changes; explain *why*, not what the diff already shows.
- **Refs**: the milestone, plus any decision the commit implements or settles. Leave it out if neither applies.
- One logical change per commit; a commit that breaks tests isn't allowed.

Examples:

```
feat(cart): compute line totals from menu prices

Prices come from the menu item, never the LLM (PLAN rule 7).

Refs: M2
```

```
build: pin python 3.14 and manage dependencies with uv

Refs: M0, D10
```
