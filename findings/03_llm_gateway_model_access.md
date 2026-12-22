# Finding 3: every summary trial hit an LLM Gateway access error first

No trial in this run failed its check. This is a stumble that every agent recovered from, in every setup.

## What happened

Task T3 asks the agent to transcribe the clip and summarize it. In 24 of 24 trials (setups A to D), the agent's first call to the LLM Gateway returned HTTP 400:

```
{"metadata":{"errors":["Your account does not have access to this LLM Gateway model"]},
 "message":"invalid request body","code":400}
```

Each trial saw this error 1 to 3 times (2 on average) before it found a way that works.

Where the saved files show the first model that an agent tried, it was a Claude model: `claude-sonnet-4-6`, `claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5` or `claude-haiku-4-5-20251001`.

## How the agents recovered

- 20 of 24 trials ended on the LLM Gateway with one of the two models this account can use (`gemma-4-31b` in 17 trials, `qwen3.5-4b-32k-fast` in 3).
- 4 of 24 trials (1 in setup C, 3 in setup D) changed to Speech Understanding summarization, which runs inside the transcript request.

## What this means

This is a free account created after Nov 17, 2026. It can call 2 of the 67 models that the gateway lists (`gemma-4-31b` and `qwen3.5-4b-32k-fast`). The agents reached first for models that this account cannot call, and none of the four setups told them so. The official skill uses `claude-sonnet-4-6` in its LLM Gateway examples (16 places), and this account cannot call that model. The error message does not say which models the account can use, so each agent had to find out by trial.

This may be a limit of free accounts only. I did not test a paid account.

## How to see it yourself

```bash
grep -l "does not have access to this LLM Gateway model" runs/T3/*/*/stream.jsonl | wc -l
```
