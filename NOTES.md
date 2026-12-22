# Notes

Working notes for the bench: model ids, findings, failure labels, decisions.

## Account

- AssemblyAI account created 2026-11-16, about 11 pm ET (already 2026-11-17 in UTC). STT-3.7 is the default for accounts created on or after 2026-11-17, so confirm the default model in 0.5 instead of assuming it.

## 0.6 Changelog and skill check (2026-11-16, 11 pm ET)

- Model id is `assemblyai-stt-3-7` (pre-recorded). The family also has `AssemblyAI-STT-3.7-Realtime` and `AssemblyAI-STT-3.7-Realtime-Agent` (launch blog dated Nov 17, 2026). Streaming ids still to confirm.
- Docs (Speech model versions and deprecations): accounts created on or after Nov 17, 2026 that omit `speech_models` get `assemblyai-stt-3-7`. Existing accounts on `universal-3-5-pro` / `universal-3-pro` switch on Dec 8, 2026. `universal-3-5-pro` and `universal-3-pro` are marked Deprecated as of Nov 17 (retirement date TBA).
- Migration guide: fallback behavior changed. With `speech_models: ["assemblyai-stt-3-7"]`, fallback to another model now depends on how language is set (with `language_detection: true` it never falls back). Worth a check in the grader.
- `assemblyai-skill` (github.com/AssemblyAI/assemblyai-skill) latest commit `f584ec5` (Nov 4, 2026): zero mentions of STT-3.7. It still says `universal-3-5-pro` is the async default and recommended model. Gap confirmed, Phase 5 stands.
- `assemblyai.com/llms/models.md` (last updated Nov 10) also has no STT-3.7 yet.
- Risk: our account was created Nov 16 ET (already Nov 17 UTC). If AssemblyAI counts it as pre Nov 17, omitting `speech_models` gives `universal-3-5-pro` until Dec 8. 0.5 settles this. Either way, grade on the model that actually ran, and the T1 prompt asks for the newest model explicitly.

Sources:
- https://www.assemblyai.com/docs/getting-started/model-versions-and-deprecations
- https://www.assemblyai.com/docs/pre-recorded-audio/assemblyai-stt-3-7-migration-guide
- https://www.assemblyai.com/blog/introducing-assemblyai-stt-3-7

## Recheck before Phase 1 (2026-12-22)

- `assemblyai-skill` latest commit is now `b28da86` (Dec 14, 2026). It still has zero mentions of STT-3.7. It still tells agents to use `universal-3-5-pro` for pre-recorded audio and `universal-3-6-pro` for streaming. Phase 5 stands.
- AssemblyAI's own agent instructions page (`/docs/agent-instructions.md`) does cover STT-3.7: `assemblyai-stt-3-7` for pre-recorded, `assemblyai-stt-3-7-realtime` and `assemblyai-stt-3-7-realtime-agent` for streaming. So the docs pin (setup B) and the skill (setup D) now disagree on the model.
- Dec 8 has passed, so every account now defaults to `assemblyai-stt-3-7` when `speech_models` is left out.
- Docs MCP server URL (from the coding agents page): `https://www.assemblyai.com/docs/mcp`, Streamable HTTP.
- Python SDK on PyPI is `assemblyai` 1.11.1. The skill names 1.8.2 as current.

## Task design (Phase 1, 2026-12-22)

- Every prompt ends with the same environment note (`tasks/_environment.txt`): a virtual environment at `./.venv`, the key in `ASSEMBLYAI_API_KEY`, ffmpeg installed. The check runs the program with `./.venv/bin/python`, so packages the agent installed are found.
- Only T1 asks for the newest model, so only T1 fails on an older model. T2, T3 and T4 record the model that really ran (`model_used`, `used_newest_model`) without failing on it. This gives two numbers per setup: pass rate, and newest model rate.
- T2 contract: `app.py`, `POST /transcribe`, multipart field `file`, JSON reply with `text`. The check starts the server, uploads `sample.mp3`, and reads the reply.
- T3 contract: `summarize.py` prints a `SUMMARY:` line, then the summary. The check fails when the API record shows the deprecated `summarization` param, or when the code has no LLM Gateway call. The summary must name at least 2 of the 6 expected words.
- T4 contract: `stream.py` exits by itself. Streaming sessions are not in the transcript list, so the check uses the printed text (at least half of the expected words), the fact that no pre-recorded transcript was created during the run, and a v3 streaming marker in the code. The streaming model is read from the code, not from the API.
- T5 (browser microphone page) skipped by choice to save time. It needs a real browser and microphone to grade.
- Bad references: T1 pins `universal-3-5-pro`. T2 returns before the transcript is ready. T3 uses `summarization: true`. T4 uses the v2 realtime endpoint (the server answers 404).

## LLM Gateway access on this account (2026-12-22)

- `GET https://llm-gateway.assemblyai.com/v1/models` lists 67 models. This free account can use only 2 of them: `gemma-4-31b` and `qwen3.5-4b-32k-fast`. Every other model, including the docs example `claude-sonnet-4-6`, returns 400 "Your account does not have access to this LLM Gateway model".
- Effect on T3: an agent that copies the docs example gets a 400 when it runs its code. It passes only when it tests its code and switches to a model the account can use. This is an account limit, not an AssemblyAI knowledge gap. Open question for Dennis: add billing to the account so the common models work, or keep the limit and report it.

## Setups (Phase 2, 2026-12-22)

- A baseline: empty folder. B docs pin: one line in `CLAUDE.md`. C docs MCP: `.mcp.json` with `https://www.assemblyai.com/docs/mcp`. D official skill: project skill at `.claude/skills/assemblyai/`.
- Official skill commit for setup D: `b28da866f25ff29aec075ec98676e8cffcb3fc23` (Dec 14, 2026). Their repo has no license file, so the skill's files are not committed here. `python3 tools/fetch_skill.py` installs them at that commit.
- Checked by hand with `python3 runner.py --smoke <letter>`: A loads nothing extra, B's `CLAUDE.md` line reaches the agent, C shows `assemblyai-docs` as connected, D lists the `assemblyai` skill.

## Runner and isolation (Phase 3, 2026-12-22)

- Each trial runs in a fresh temp folder outside the repo, with a scrubbed environment (no `CLAUDE_*`, `ANTHROPIC_*` or `MCP_*` variables), `--setting-sources project` and `--strict-mcp-config`. A separate `CLAUDE_CONFIG_DIR` was not needed, and it would have needed a new sign-in.
- Checked on the dry run's `system/init` event: no personal skills, no plugins except the built in ones, no MCP servers, and the agent could not quote any personal `CLAUDE.md`.
- Agent model is pinned to `claude-sonnet-5-6`. Allowed tools are the same in every setup: Read, Write, Edit, Bash, Glob, Grep, WebFetch, WebSearch, Skill, Task, and the docs MCP server's tools. So every setup can reach the web through Bash. The setups differ only in what they put in front of the agent.
- The key is redacted from every saved stream and file copy. `results.csv` is committed. `runs/` is not.
- Dry run (T1, setup A, 1 trial): passed, `assemblyai-stt-3-7` really ran, 6 turns, 26 seconds, $0.10 at list price, 119k input tokens (mostly cache reads), 2.2k output tokens. The baseline agent found STT-3.7 by itself: it read `llms.txt` and the migration guide with curl.
- Usage estimate for the full run (4 tasks, setups A to E). The dry run is the cheapest case, so expect 2 to 3 times its cost on average: about $12 to $18 for 60 trials (3 per task and setup) and $24 to $36 for 120 trials (6 per task and setup). Hard cap from `--max-budget-usd 1`: $60 and $120. Wall time about 2 to 3 hours and 4 to 6 hours, one trial at a time.

## T3 check widened before the T3 trials (2026-12-22)

- AssemblyAI documents two current ways to summarize: LLM Gateway, and Speech Understanding summarization (`speech_understanding.request.summarization` on the transcript request, open beta). The official skill recommends Speech Understanding first. The first T3 check accepted only LLM Gateway, which would have been a grader bug.
- The T3 check now accepts either one. Proof of LLM Gateway: a gateway call in the code. Proof of Speech Understanding: the API's own record of the transcript holds a `speech_understanding` summarization result. The deprecated top level `summarization` param still fails.
- This change was made before any T3 trial ran, so no trial needed a rerun.

## Patched skill for setup E (5.1, 2026-12-22)

- `findings/skill.patch` is the whole change: 21 lines added, 8 removed, in `SKILL.md` and `references/api-reference.md`. It applies cleanly to their commit `b28da86`.
- What it adds: STT-3.7 as the model family for new code (pre-recorded and both streaming IDs, the default change dates, the deprecations), SDK versions 1.11.1 (Python) and 4.44.1 (Node) from PyPI and npm, and the 60 requests per minute polling limit with its 429 and `Retry-After`.
- Every fact in the patch comes from AssemblyAI's own docs pages read on 2026-12-22, or from the package registries. The reference files still show the old model names in their examples. The patch tells the agent to swap them, to keep the diff small.
- `python3 tools/fetch_skill.py` builds setup E by applying the patch to the pinned commit.

## Setup A results and failure labels (4.1 to 4.3, 2026-12-22)

- 24 trials (4 tasks, 6 trials each). First verdicts: T1 6/6, T2 6/6, T3 0/6, T4 6/6.
- Failure labels:
  - T3/A/1 to T3/A/6: **grader bug**, all six. Each program called LLM Gateway at `https://llmgw.us.assemblyai.com/v1/chat/completions`, the host in AssemblyAI's LLM Gateway quickstart. The check only knew the older host `llm-gateway.assemblyai.com` (the one in the agent instructions page and in the official skill), so it said "no LLM Gateway call". The summaries were correct.
- Fix: the gateway marker in `lib/grade.py` now accepts both hosts and the `/v1/chat/completions` path, with tests.
- Rerun: `python3 runner.py --regrade T3/A/1,...,T3/A/6` ran the fixed check again on each trial's saved files. The agent was not run again, so each trial is still the same piece of work. All six pass. The six old rows are in `results_superseded.csv` (not committed).
- After the fix: setup A is 24/24, newest model in 24/24, no static findings, no false success. No agent mistakes in setup A.
- Side finding: AssemblyAI's own pages name two different LLM Gateway hosts (`llm-gateway.assemblyai.com` and `llmgw.us.assemblyai.com`). Both work.
- Side finding: the account's LLM Gateway limit (2 usable models of 67) did not stop the baseline agent. Every T3 trial ran its code, saw the 400, and ended on `gemma-4-31b`. It cost time: T3 averaged about 150 seconds, against about 25 seconds for T1.
- From now on each trial also saves `requirements.freeze.txt`, so a regrade can rebuild the same packages.
