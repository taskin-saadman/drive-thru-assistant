# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

Progress is recorded in `DEVLOG.md`. Two docs govern all work:

- `docs/PLAN.md`: the source of truth for scope, decisions and milestones. If a task is not in it, it is out of scope.
- `DESIGN.md`: the UI design system (colours, typography, components, spacing). Read it before any frontend work and follow it exactly.

## Commands

The project uses `uv` with Python 3.14 (decision D10). Never use bare `pip` or `python`; go through `uv`.

```bash
uv run pytest -m ollama                          # opt-in live test against local Ollama
uv run python -m drivethru.llm                   # smoke: get a tool call from the D9 model
uv run python -m drivethru.voice --download      # fetch the speech models (once, ~550 MB)
uv run python -m drivethru.voice order.wav       # take an order from a recording
uv run python -m drivethru.web                   # serve the app on http://127.0.0.1:8000
uv run pytest -m voice                           # opt-in live audio tests (models + Ollama)
uv add <pkg>            # runtime dependency (ask first, per PLAN rule 5)
```

`uv.lock` is committed; CI and the Stop hook use `--locked`, so update the lock (`uv add`/`uv lock`) whenever `pyproject.toml` changes. The README (written in M7) documents setup with `uv`.

## What is being built

A local, voice-only drive-thru ordering web app (v0.1.0 is a skeleton prototype). The customer clicks "Start order" once, then everything is spoken: Silero VAD detects end of turn, faster-whisper transcribes (CPU), an agent uses retrieved menu items and tools to update the cart, and Piper speaks the reply (CPU). The LLM runs on the GPU via Ollama (later will transition to `llama.cpp` after prototyping is done). Zero paid APIs; it must run on one laptop with a 4GB-VRAM GPU and 16GB RAM.

## Planned architecture (`src/drivethru/`)

Per turn: audio → VAD endpoint → STT → `Retriever` returns top-k menu items → `LLMClient` (Ollama) with tools → cart update → reply text → TTS → audio. One turn at a time: the mic is closed while the agent speaks.

Keep the `LLMClient` interface backend-agnostic: a llama.cpp adapter with grammar-constrained JSON comes in v0.2.0.

The backend is authoritative for agent state (Idle, Listening, Thinking, Speaking, Done) and pushes changes over the WebSocket; the frontend never infers state itself.

## Invariants (enforced in code, not left to the LLM)

- Cart and totals live in code, not in the LLM context. The LLM never states prices; replies use values returned by cart and menu tools.
- The end-of-order check is mandatory: after each item ask "anything else?"; on "no", read back the full order and total and ask for confirmation; a correction reopens the order. The order never closes without this check.
- No text input, chat box or typed fallback anywhere in the UI. Text may be injected at the agent layer in tests only.
- McDonald's attribution appears only in `README.md`, never in the app UI, user-facing prompts, generated audio or the wiki.

## Workflow rules (from `docs/PLAN.md` §8)

- One milestone (M0–M7) per branch, one PR into `main`. Use plan mode before writing code for a milestone and wait for approval.
- Branch names: `m<N>-<short-kebab-name>`, e.g. `m0-repo-setup`, `m1-llm-client`, `m2-menu-cart`.
- Stop and ask at any **Open** decision a milestone touches.
- Do not add dependencies, change the repo layout in `docs/PLAN.md` §7, or start out-of-scope work without asking.
- Run `uv run pytest` before every commit and keep CI green.
- When a milestone is done, append a summary of what changed to `DEVLOG.md`.
- After opening a milestone PR, run `/code-review medium <PR#> --comment` on it, fix the findings you agree with, and post a follow-up comment on the PR saying what was fixed and why.
- Each version ships as a GitHub release with a semver tag (`v0.1.0`, ...).
- After a PR is merged into `main`, update the GitHub wiki by following the `update-wiki` skill.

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
