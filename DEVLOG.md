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

## M2: menu and cart (2026-12-25)

- D7 and D8 decided: v0.1.0 uses a hand-curated JSON fixture of 15
  popular items (`data/fixtures/menu_sample.json`), with approximate,
  unverified prices and breakfast excluded. Full menu ETL moves to v0.2.0.
- `src/drivethru/menu/`: frozen item, size and modifier models with
  integer-cent prices. Items have à la carte `sizes` and optional
  `meal_sizes`, where a meal is a main with fries and a drink. `Menu`
  indexes items and does a case-insensitive substring search (M3 replaces
  it). `load_menu` validates the file and reports errors with item context.
- `src/drivethru/cart/`: `Order` holds line items (size, meal flag,
  quantity, modifiers) and computes every price from the menu. Switching
  a line to or from a meal re-resolves the size and rejects one that does
  not fit. `CartTools` exposes `search_menu`, `add_item`, `update_item`,
  `remove_item` and `get_order` as `ToolSpec`s. Errors come back as
  `{"error": ...}` for the model to read.
- Tests cover loading and validation, add/update/remove, meal and
  modifier pricing, rejected options (which leave the order unchanged),
  and the tool results. `uv run pytest`: 80 passed.
- Known gaps: prices are approximate, the modifier list is a small
  subset, and meal drink swaps are not modelled. Real menu data arrives
  with D7/D8 in v0.2.0.

## M3: retrieval (2026-12-26)

- `src/drivethru/retrieval/`: a `Retriever` protocol (`search(query, k)`,
  best match first, only items that match) and `BM25Retriever`, which
  indexes each item once. Stdlib only, so no new dependency or model.
- The index covers the item name (weighted x3), category, size names,
  a "meal" flag for items with meal sizes, and modifier names. Meal
  contents (fries, drink) are not indexed, so a meal cannot outrank the
  item it contains.
- Query normalisation: lower-case, filler words dropped, plurals reduced
  ("fries" and "fry" both map to "fry"), "Mc" prefixes also indexed without
  the prefix ("nuggets" finds McNuggets), and adjacent query words joined
  ("cheese burger" finds Cheeseburger).
- `CartTools` takes an optional `Retriever` (default `BM25Retriever`) and
  uses it for `search_menu`. The substring `Menu.search` is removed.
- "large fries" ranks the fries item first (M3 done criterion). Tests in
  `tests/test_retrieval.py` cover phrasings, ties, `k` and blank or filler
  queries. `uv run pytest`: 116 passed.
- Known gaps: no synonyms ("soda" for "coke"), no phonetic matching, no
  hybrid retrieval. These are v0.3.0 (PLAN section 6). Whole words only:
  "cheese" does not find "Cheeseburger" (it finds items with cheese as a
  modifier), because matching inside words would add noise.

## M4: agent loop (2026-12-27)

- `src/drivethru/agent/`: `Agent.handle_turn(utterance)` returns a
  `TurnResult` (the reply to speak and the order phase). Each turn
  retrieves the top-k menu items, runs the model's tool calls against the
  cart (`CartTools`), and stops after `max_rounds` (default 4) so a model
  that keeps calling tools cannot hang the turn.
- Phases (`phases.py`): TAKING_ITEMS, CONFIRMING_END ("anything else?"),
  READ_BACK, DONE. A pure transition table decides every move, so the
  model cannot reach DONE without the read-back. The model can only
  suggest `end_items`, which moves straight to READ_BACK (customers who
  say they are finished do not get a second "anything else?").
- Replies are written in code from cart results, never from the model's
  text, so no price comes from the LLM (PLAN rule 7). Read-back uses the
  cart's own `get_order` output.
- Gate answers (`classify.py`): exact phrases ("yes", "that's all", ...)
  are read in code. Anything else gets a one-word yes/no/unsure label
  from the model, and "unsure" re-asks. Code still makes the transition.
- Corrections at the read-back ("no, make the fries medium") reopen the
  order and apply the change in the same turn, then go through the
  "anything else?" check again.
- Known gaps: replies are fixed templates, so wording is plain. Ollama
  tool calls are untested against the live model; M4 tests use a scripted
  `ScriptedLLM`. History is trimmed to 40 messages with no summary.
  Retrieval is BM25 only (M3).
- Tests: `tests/test_agent_phases.py` (transition table) and
  `tests/test_agent.py` (scripted transcripts: 3-item order with checks,
  end-of-order check, correction during read-back, unclear answers, price
  invariants, tool cap, empty-order guard, history bound).

## M4 follow-up: live model tests (2026-12-27)

- `tests/test_agent_ollama_live.py` runs the agent loop against the real
  `qwen3.5:4b` (22 tests, about 3 minutes, opt-in with `-m ollama`). The
  first run failed 3 of 16 tests and led to the fixes below.
- Extra items: "a small coke" also retrieved every item sold in small, and
  the model added some of them. Items that match only on a size or "meal"
  are now dropped when another item matches on more than that. The prompt
  also says the menu list is not a list of items to add.
- Wrong removal: "actually no, that's everything" removed the last item.
  The history now holds the gate answers and the agent's replies, and the
  prompt says to remove items only when asked.
- Missing sizes: the model picked a size when none was said. Code now
  rejects a size the customer did not say and asks "What size ...?" for
  meals and any item sold in several sizes. The phase stays TAKING_ITEMS
  until it is answered.
- "make that two" after an item was dropped at "anything else?". It now
  reaches the item path.
- Errors that the model already corrected are no longer spoken, and the
  tool loop stops at `end_items`.
- Known gaps: sizes must be said as "small", "medium" or "large". The size
  check looks at the whole utterance, so in "a large big mac meal and a
  coke" the model could still make the Coke large. The live tests use
  temperature 0 and a fixed seed, so they do not cover every phrasing.
- Fixed in review of PR #7: a failed item is corrected or spoken before the
  read-back. An open size question is asked once more, then the item is
  left off out loud. A different request no longer counts as the answer,
  and a size said before a failed call is remembered.
- `uv run pytest`: 182 passed. `uv run pytest -m ollama` on the agent
  file: 22 passed.

## M5: audio pipeline (2026-12-28)

- `src/drivethru/voice/`: `Endpointer` cuts a stream into utterances using
  Silero speech probabilities (800 ms of silence ends a turn), `WhisperSTT`
  transcribes, `PiperTTS` speaks, and `VoiceSession` runs one turn through
  them and the agent. STT, TTS and the detector sit behind protocols.
- `uv run python -m drivethru.voice order.wav` takes an order from
  recordings and writes each reply as a WAV file. `--download` fetches the
  models once; nothing is fetched while taking an order.
- New dependencies and models: D11, D12. `LICENSE-GPL` added for piper-tts
  (D13). PyAV is held below 19, which broke faster-whisper 1.2.1's decoder.
- Quantities: Whisper heard "two large fries" as "to large fries", so one
  was added. A short quantity hint fixed this in all trials. On noise
  Whisper repeats the hint, so segments with a no-speech score above 0.4
  are dropped (speech scored up to 0.12, noise 0.55 or more), and the
  detector rejected all the noise samples before that.
- Sampling: with Ollama's default settings the model ignored 2 of 14 clear
  orders. The script uses temperature 0 and a fixed seed, as the M4 live
  tests do. M6 must do the same.
- Agent fix: "no order line with id 2" was spoken when the model updated a
  line before adding it. That error is now treated as corrected.
- Blank transcripts ask the customer to repeat without calling the agent.
  Prices are spoken as "24 dollars and 5 cents".
- Done check (2027-01-01): a real recorded order of 7 turns, with a
  correction at the read-back, reached DONE with the right cart and total.
  The only transcript slip was "coke's" for "Cokes". Each turn took about
  1 s to transcribe and up to 10 s in the agent (the first turn).
- Known gaps: one real speaker in one recording; the other trials used
  Piper as the customer. In those "No, make the fries medium" was heard as "Now make ..."
  and "Four small Cokes" as "Four small cakes" once.
- Fixed in review of PR #8: "yeah, 20" at the read-back closed the order
  with the old quantity; a yes that holds a number now repeats the
  read-back. This also re-asks after harmless numbers ("100% right").
  Backend failures are logged, because the customer only hears an apology.
  Undecodable recordings give a clean error.

## M6: web app (2027-01-01)

- `src/drivethru/web/`: `uv run python -m drivethru.web` serves the page on
  127.0.0.1. `WebSession` owns the state (Idle, Listening, Thinking,
  Speaking, Done) and pushes every change over one WebSocket, along with the
  captions, the order with formatted amounts, and each reply as WAV audio.
- The mic is closed outside Listening on both sides: the browser stops
  sending and the server drops what still arrives. Listening starts again
  when the browser reports the end of playback, or 5 s after it was due.
- Frontend: plain HTML, CSS and JavaScript per `DESIGN.md`. An audio worklet
  resamples the mic from the device's rate to 16 kHz.
- New dependencies: D14. Greeting, failures and the reset after Done: D15.
  `DESIGN.md` now specifies them, and says that the Listening disc itself
  scales (a white inner disc on a white disc could not be seen).
- Startup loads all models and sends the LLM one message, so a missing model
  or a stopped Ollama is reported before the page is served.
- The socket refuses pages from other websites, because browsers let any
  site connect to localhost.
- Checks: `tests/test_web.py` covers the state sequence, failures and
  disconnects with fake models. `tests/test_web_live.py` (`-m voice`) places
  a 6-turn order with a correction over the socket with the real models. A
  scripted order also ran in headless Firefox with its fake mic.
- Known gaps: a customer who leaves mid-order keeps the session listening
  until the page is closed. Ollama unloads the model after a few idle
  minutes, so the first turn after a break is slower.
- Fixed in review of PR #9: two failed LLM turns in a row now drop the order
  (before, the apology repeated for ever). A connection lost after Done shows
  no failure message. The mic waits for the speaker's output delay. Only the
  order lines scroll, so the total stays visible. Host names other than
  127.0.0.1 and localhost are refused (DNS rebinding).
