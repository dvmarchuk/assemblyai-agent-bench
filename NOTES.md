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
