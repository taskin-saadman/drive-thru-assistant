# PLAN.md: Drive-Thru Voice Ordering Agent

> Source of truth for scope. If a task is not in this file, it is out of scope.
> UI look and feel is governed by [`DESIGN.md`](/DESIGN.md) (project root). Read it before any frontend work.

## 1. Goal

A local web app where a customer orders from the McDonald's menu entirely by voice, as at a real drive-thru. There is no typing anywhere in the user flow. An agent builds the order using retrieved menu data; prices and item facts come from the menu data, never from the model.

## 2. Constraints

- Runs on one laptop: Ubuntu, i7-11800H, 16GB RAM, RTX 3050 Ti (4GB VRAM).
- Zero paid APIs. Open-source models only.
- Speech models run on CPU; the LLM gets the GPU.
- McDonald's attribution appears in `README.md` only, never in the app UI, prompts shown to users, or generated audio.

## 3. Decisions

| ID | Decision | Status |
| --- | --- | --- |
| D1 | v0.1.0 is a skeleton prototype: voice-only ordering + RAG | Decided |
| D1a | Voice-only: no text input anywhere in the UI; the user speaks, the agent speaks back | Decided |
| D1b | Hands-free turn-taking with voice activity detection (VAD); one "Start order" click is the only non-voice action, because browsers require a click before mic access | Decided |
| D2 | LLM served by Ollama in v0.1.0; switch to llama.cpp for strict JSON tool output in a later version | Decided |
| D3 | Web app: FastAPI backend, WebSocket, browser frontend styled per `DESIGN.md` | Decided |
| D4 | Real McDonald's Australia menu; README states all food items belong to McDonald's Australia Limited | Decided |
| D5 | Every version ships as a GitHub release with a semver tag (`v0.1.0`, `v0.2.0`, ...) | Decided |
| D6 | Order state (cart, totals) lives in code, not in the LLM's context | Decided |
| D7 | Menu data source: for v0.1.0, a hand-curated fixture of 15 popular items (prices approximate, no ETL or scraping); full menu ETL deferred to v0.2.0 | Decided |
| D8 | Menu storage format: JSON (`data/fixtures/menu_sample.json`) | Decided |
| D9 | Ollama model: `qwen3.5:4b` (Q4_K_M, supports tool calling) with thinking disabled: every request sends `think: false` | Decided |
| D10 | Python 3.14, managed with `uv`: `pyproject.toml`, committed `uv.lock` and `.python-version`; dependencies added with `uv add`, commands run with `uv run` | Decided |
| D11 | Speech dependencies: `faster-whisper`, `piper-tts`, `numpy`, `onnxruntime`. Silero VAD runs from the ONNX file bundled with faster-whisper; the `silero-vad` package is not used because it needs torch | Decided |
| D12 | Speech models: Whisper `small.en` (int8) and the Piper voice `en_GB-cori-medium` (CC BY 4.0, credited in `README.md`) | Decided |
| D13 | Licensing: this project's code is MIT (`LICENSE`); `LICENSE-GPL` holds the GPLv3 text because piper-tts is GPL-3.0-or-later | Decided |
| D14 | Web dependencies: `fastapi`, `uvicorn` and `websockets`, without the `standard` extras. The frontend is plain HTML, CSS and JavaScript with no build step | Decided |
| D15 | Session behaviour: the agent greets first, then the mic opens. A denied mic, lost connection or backend failure (for the LLM, two failed turns in a row) returns to Idle with a short message and drops the order (no reconnect). A confirmed order stays on screen for 15 seconds, then the backend sends Idle | Decided |

The v0.1.0 menu is the hand-entered fixture of 15 popular items in `data/fixtures/menu_sample.json`. Breakfast is excluded.

## 4. v0.1.0 scope: skeleton prototype

### In scope
- Voice-only ordering in the browser: one click starts the session, then everything is spoken.
- Hands-free turn-taking: Silero VAD detects when the customer stops speaking, then the turn is processed.
- Speech-to-text with faster-whisper (CPU) and text-to-speech with Piper (CPU). One turn at a time: the mic is muted while the agent speaks.
- Voice-controlled flow with an explicit end-of-order check:
  1. After each item is added, the agent confirms it briefly and asks a closing prompt such as "Would you like anything else?" or "Is that all?".
  2. "Yes" or a new item continues the order; "no", "that's all" or similar ends item-taking.
  3. The agent reads back the full order and total and asks for confirmation; "yes" closes the order, a correction reopens it.
  4. The agent never ends the order without this check.
- Basic RAG: retrieve relevant menu items for each customer turn and pass only those to the LLM.
- Agent tools: `search_menu`, `add_item`, `update_item`, `remove_item`, `get_order`.
- Cart with line items, sizes, quantities, modifiers and a total computed in code. A meal is a main with fries and a drink, priced per meal size (small, medium, large).
- Read-only screen: live order panel plus captions of what was heard and said (display only, no input field).
- Responsive agent-state indicator, always visible, so the customer knows whose turn it is:

  | State | Meaning | UI behavior |
  | --- | --- | --- |
  | Idle | Session not started | "Start order" button only |
  | Listening | Mic open, waiting for or hearing the customer | Indicator reacts live to mic input level |
  | Thinking | Turn ended; transcribing, retrieving, calling the LLM | Distinct busy animation; mic closed |
  | Speaking | Agent audio playing | Indicator animates with playback; caption shows the reply |
  | Done | Order confirmed | Final order and total shown |

  The backend sends state changes over the WebSocket; the frontend never guesses state. Visual styling of every state follows `DESIGN.md`.
- Minimal tests for the cart and tools.

### Out of scope for v0.1.0
- Streaming speech recognition, barge-in (interrupting the agent mid-reply), noise handling.
- Any text input, including a typed fallback.
- Hybrid retrieval, rerankers, phonetic name matching.
- Grammar-constrained JSON (comes with llama.cpp).
- Evaluation suite, benchmarks, latency targets.
- Full menu ETL (D7, D8).
- Upselling, deals, payments, POS integration, accounts, deployment or hosting.
- Multiple languages.

## 5. Milestones (v0.1.0)

Each milestone is one branch and one PR into `main`. Stop at every **Open** decision it touches and ask.

| # | Milestone | Done when |
| --- | --- | --- |
| M0 | Repo setup with `uv` (D10): `pyproject.toml`, `uv.lock`, `src/` layout, pytest, GitHub Actions running tests | CI passes on an empty test |
| M1 | Ollama wired up behind an `LLMClient` interface, using the D9 model | A script gets a tool call back from the model |
| M2 | Menu loader over the fixture; cart model and tools with unit tests | `pytest` covers add, update, remove and totals |
| M3 | Retrieval: index item text, return top-k for a query, behind a `Retriever` interface | Query "large fries" returns the fries item first |
| M4 | Agent loop: retrieval, then LLM with tools, then cart update, then reply; order phases (taking items, confirming end of items, final read-back, done) tracked in code | Automated tests that feed transcripts to the agent (tests only, never user-facing) cover a 3-item order, the "anything else?" check, and a correction during read-back |
| M5 | Audio pipeline: VAD endpointing, faster-whisper, Piper, as a standalone module | Recorded WAV orders are transcribed, answered and spoken back by a script |
| M6 | Web app: FastAPI + WebSocket mic streaming, "Start order" button, agent-state indicator (Idle, Listening, Thinking, Speaking, Done), captions and live order panel per `DESIGN.md` | A full order, including the "anything else?" check and final read-back, is placed in the browser by voice alone, and the indicator shows the correct state at every step |
| M7 | README (setup with `uv`, demo GIF or video, McDonald's attribution), tag and publish `v0.1.0` | GitHub release `v0.1.0` exists |

## 6. Later versions (not planned in detail yet)

- `v0.2.0`: menu ETL (D7, D8), llama.cpp with grammar-constrained tool calls, evaluation suite.
- `v0.3.0`: hybrid retrieval and phonetic matching, streaming speech recognition, barge-in, noise robustness.
- `v1.0.0`: polished demo and write-up.

Each gets its own scoped section here before work starts.

## 7. Repo layout

```
.
├── DESIGN.md
├── docs/
│   └── PLAN.md
├── README.md
├── LICENSE         # MIT, this project's code
├── LICENSE-GPL     # GPLv3, for piper-tts (D13)
├── pyproject.toml
├── uv.lock
├── .python-version
├── data/
│   └── fixtures/menu_sample.json
├── src/drivethru/
│   ├── llm/        # LLMClient interface + Ollama adapter
│   ├── menu/       # loading, item model
│   ├── retrieval/  # Retriever interface + v0.1 implementation
│   ├── cart/       # order state and tools
│   ├── agent/      # turn loop
│   ├── voice/      # VAD endpointing, STT and TTS wrappers
│   └── web/        # FastAPI app, WebSocket, static frontend
└── tests/
```

## 8. Rules for Claude Code

1. Work on one milestone at a time, on its own branch.
2. Use plan mode before writing code for a milestone; wait for approval.
3. Read `DESIGN.md` before any frontend change and follow it exactly.
4. Never add a text input, chat box or typed fallback to the UI. Text may be injected at the agent layer in tests only.
5. Do not add dependencies, change the layout above, or start out-of-scope work without asking.
6. Order phases and the end-of-order check are enforced in code, not left to the LLM's judgment.
7. The LLM never states prices; replies use values returned by cart and menu tools.
8. Never show McDonald's attribution in the app; it belongs in `README.md` only.
9. Run `uv run pytest` before every commit; keep CI green.
10. When a milestone is done, summarize what changed and append it to `DEVLOG.md`.
