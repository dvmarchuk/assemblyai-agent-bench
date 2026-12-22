# Finding 1: with the official skill, the agent uses the older pre-recorded model

No trial in this run failed its check. This is a case where the program works, but the agent chose an older model because the skill told it to.

## What happened

Setup D gives the agent AssemblyAI's official skill (repo `AssemblyAI/assemblyai-skill`, commit `b28da86`, Dec 14, 2026).
Tasks T2 (FastAPI upload endpoint) and T3 (transcribe and summarize) do not say which model to use.

| setup | T2 and T3 trials | API reports `assemblyai-stt-3-7` | API reports `universal-3-5-pro` |
|---|---|---|---|
| A, nothing | 12 | 12 | 0 |
| B, docs pin | 12 | 12 | 0 |
| C, docs MCP | 12 | 12 | 0 |
| D, official skill | 12 | 0 | 12 |

The model name comes from the `speech_model_used` field of the transcript record that the AssemblyAI API returns. It does not come from the agent's summary.

## Why

The skill says this, and it never mentions STT-3.7:

```
**Pre-recorded/async and Sync STT: use `universal-3-5-pro`.**
```

(`setups/D_official_skill/.claude/skills/assemblyai/SKILL.md`, line 75)

The agent followed it. From `runs/T2/D/1/work/app.py`:

```python
config = aai.TranscriptionConfig(speech_models=["universal-3-5-pro", "universal-2"],
                                 language_detection=True)
```

In setups A and B the agent read the live docs in 23 of these 24 trials. In setup D it made no web lookup in any T2 or T3 trial. It trusted the skill and stopped checking.

## The contrast with T1

T1 asks for "AssemblyAI's newest model". In setup D all 6 T1 trials still used `assemblyai-stt-3-7`. In every one, the agent loaded the skill, then went to the live docs and found the newer model. So the skill is only overruled when the prompt tells the agent to look for something newer.

## How to see it yourself

```bash
python3 summarize.py
grep -n "universal-3-5-pro" runs/T2/D/*/work/app.py runs/T3/D/*/work/summarize.py
```
