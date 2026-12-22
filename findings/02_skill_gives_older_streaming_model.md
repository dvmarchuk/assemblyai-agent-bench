# Finding 2: with the official skill, the agent streams with the older model

No trial in this run failed its check. This is the streaming side of finding 1.

## What happened

Task T4 asks the agent to stream the clip to AssemblyAI for real time transcription. The prompt does not name a model.

| setup | T4 trials | code names `assemblyai-stt-3-7-realtime` | code names `universal-3-6-pro` |
|---|---|---|---|
| A, nothing | 6 | 6 | 0 |
| B, docs pin | 6 | 6 | 0 |
| C, docs MCP | 6 | 6 | 0 |
| D, official skill | 6 | 1 | 5 |

For streaming, the model name comes from the agent's code. A streaming session leaves no transcript record that the check can read, so this number is weaker than the one in finding 1.

## Why

The skill says this, and it never mentions the STT-3.7 realtime models:

```
**Streaming: use `universal-3-6-pro`.**
```

(`setups/D_official_skill/.claude/skills/assemblyai/SKILL.md`, line 73)

The agent followed it. From `runs/T4/D/3/work/stream.py`:

```python
RealTimeParameters(speech_model="universal-3-6-pro", sample_rate=SAMPLE_RATE)
```

Without the skill, the agent read the live docs and wrote this instead. From `runs/T4/B/1/work/stream.py`:

```python
speech_model=SpeechModel.assemblyai_stt_3_7_realtime,
```

## What every setup got right

All 24 streaming trials, in every setup, used the current v3 streaming endpoint. No agent used the old v2 realtime endpoint, with or without the skill.

## How to see it yourself

```bash
grep -n "speech_model" runs/T4/*/*/work/stream.py
```
