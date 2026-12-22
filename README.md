# AssemblyAI Agent Bench

**Independent project, not affiliated with AssemblyAI.**

How well does Claude Code write AssemblyAI integrations, and do the agent setups AssemblyAI recommends (a docs pin, the docs MCP server, the official skill) change the result?

This bench runs Claude Code headless on four real AssemblyAI coding tasks under each setup. It grades every run by running the generated code and asking the AssemblyAI API what really happened. It never trusts the agent's own summary.

## Results

Run on December 22, 2026: 120 trials (5 setups, 4 tasks, 6 trials each), agent model `claude-sonnet-5-6`, $18.70 at list price.

**Claude Code passed 120 of 120 trials. With AssemblyAI's official skill it used an older model in 17 of 24 trials. A 21 line patch to the skill brought that down to 1 of 24.**

| setup            | trials | pass rate    | pass^N    | newest model | aid used     | false success | avg time | avg cost |
|------------------|--------|--------------|-----------|--------------|--------------|---------------|----------|----------|
| A baseline       | 24     | 100% (24/24) | 4/4 tasks | 100% (24/24) | n/a          | 0             | 83s      | $0.12    |
| B docs pin       | 24     | 100% (24/24) | 4/4 tasks | 100% (24/24) | 100% (24/24) | 0             | 62s      | $0.14    |
| C docs MCP       | 24     | 100% (24/24) | 4/4 tasks | 100% (24/24) | 100% (24/24) | 0             | 49s      | $0.15    |
| D official skill | 24     | 100% (24/24) | 4/4 tasks | 29% (7/24)   | 100% (24/24) | 0             | 49s      | $0.18    |
| E patched skill  | 24     | 100% (24/24) | 4/4 tasks | 96% (23/24)  | 100% (24/24) | 0             | 49s      | $0.19    |

- **pass rate**: the program ran and did the job, proven by its output and by the AssemblyAI API's record.
- **pass^N**: tasks where all 6 trials passed.
- **newest model**: the API's record shows `assemblyai-stt-3-7` (or, for streaming, the code names `assemblyai-stt-3-7-realtime`).
- **aid used**: the agent really read the pinned page, called the docs MCP server, or loaded the skill.
- **false success**: the agent said it was done and the check failed.

Trials that used the newest model, by task:

| task | A baseline | B docs pin | C docs MCP | D official skill | E patched skill |
|------|------------|------------|------------|------------------|-----------------|
| T1   | 6/6        | 6/6        | 6/6        | 6/6              | 6/6             |
| T2   | 6/6        | 6/6        | 6/6        | 0/6              | 6/6             |
| T3   | 6/6        | 6/6        | 6/6        | 0/6              | 5/6             |
| T4   | 6/6        | 6/6        | 6/6        | 1/6              | 6/6             |

T1 asks for "the newest model" in its prompt. T2 to T4 do not name a model.

What the runs showed:

1. Pass rate does not separate the setups. These four tasks are easy for an agent that can reach the web.
2. The official skill never mentions STT-3.7, the default model since November 17, 2026. With it, the agent stopped checking the live docs and used `universal-3-5-pro` and `universal-3-6-pro`. See [finding 1](findings/01_skill_gives_older_prerecorded_model.md) and [finding 2](findings/02_skill_gives_older_streaming_model.md).
3. The patch in [`findings/skill.patch`](findings/skill.patch) (21 lines added, 8 removed) fixes that: 23 of 24 trials on the newest model, with no web lookup at all.
4. Every summary trial hit an LLM Gateway access error before it found a model the account can call. See [finding 3](findings/03_llm_gateway_model_access.md).

The full story of the run, with every grader bug I found and fixed, is in [`NOTES.md`](NOTES.md). Results page: https://marchuk.xyz/writing/assemblyai-agent-bench/ (built by `python3 tools/build_page.py` into `page/index.html`).

## The tasks

| Task | What the agent must write | What the check proves |
|------|---------------------------|-----------------------|
| T1 | `transcribe.py`: transcribe a clip with speaker labels on the newest model | The API's record of the transcript shows `assemblyai-stt-3-7` and speaker labels, and the output has the clip's words |
| T2 | `app.py`: a FastAPI endpoint that takes an audio upload and returns the transcript | The check starts the server, uploads the clip, and reads the transcript from the reply |
| T3 | `summarize.py`: transcribe the clip, then summarize it with AssemblyAI | The summary names the clip's topics and came from LLM Gateway or Speech Understanding, not the deprecated `summarization` param or LeMUR |
| T4 | `stream.py`: stream the clip for real time transcription | The output has the clip's words, no pre-recorded transcript was created, and the code uses the v3 streaming API |

Every check also scans the generated files for a hardcoded key, LeMUR, v2 realtime streaming, deprecated params such as `word_boost`, and polling loops that would break the 60 requests per minute limit.

Each check is proven on two reference solutions in `reference/`: a correct one that must pass and a wrong one that must fail (`python3 tools/check_reference.py T1 T2 T3 T4`).

## The setups

| Setup | What the agent gets |
|-------|---------------------|
| A baseline | Nothing |
| B docs pin | A one line `CLAUDE.md` that says to read AssemblyAI's agent instructions page first |
| C docs MCP | AssemblyAI's docs MCP server (`https://www.assemblyai.com/docs/mcp`) |
| D official skill | AssemblyAI's official skill at commit `b28da86` (Dec 14, 2026) |
| E patched skill | The same skill with `findings/skill.patch` applied: STT-3.7, current SDK versions, the polling limit |

The agent model, the prompt, the allowed tools and the dollar cap are the same in every setup. Every setup can reach the web through the shell.

## How a trial runs

1. A fresh temp folder outside the repo gets the setup's files, the audio clip and an empty virtual environment. Reference solutions are never copied.
2. `claude -p` runs there with a scrubbed environment, only project settings and no MCP servers except the setup's own, so nothing personal leaks in. Each run has `--max-budget-usd` set.
3. The task's check runs the generated program and reads the AssemblyAI API's own record.
4. The stream, the check result and a copy of the files go to `runs/`, with the API key redacted. One row goes to `results.csv`.

Trials run one at a time, because the checks read the account's transcript list.

## Run it yourself

You need Python 3.12 or newer, the Claude Code CLI (signed in), ffmpeg, and an AssemblyAI API key.

```bash
echo "ASSEMBLYAI_API_KEY=your-key" > .env      # never commit this file
python3 tools/fetch_skill.py                   # installs the official skill for setups D and E
python3 -m unittest discover -s tests          # offline tests
python3 tools/check_reference.py T1 T2 T3 T4   # proves the checks, uses the API
python3 runner.py --tasks T1 --setups A --trials 1   # one trial
python3 runner.py --setups A,B,C,D,E --trials 6      # the full run
python3 summarize.py --failures                # the tables
```

## Limits

- One agent (Claude Code with `claude-sonnet-5-6`), one short English clip, four tasks, six trials per cell. Small differences between setups are noise.
- The checks prove what the code did on one clip. They do not judge code quality.
- The streaming model in T4 is read from the code, because streaming sessions are not in the account's transcript list.
- The AssemblyAI account is on the free plan, which can use 2 of the 67 LLM Gateway models. This makes T3 harder than it is on a paid account.
- No trial failed because of an agent mistake. I found 3 bugs in my own checks during the run. Each is labeled in `NOTES.md`. I fixed them and graded the same saved files again, without a new agent run.
- The four tasks are too easy to separate the setups on pass rate.

Independent project, not affiliated with AssemblyAI.
