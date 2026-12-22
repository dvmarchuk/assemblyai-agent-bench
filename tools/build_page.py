#!/usr/bin/env python3
"""Build the results page (page/index.html) from results.csv.

  python3 tools/build_page.py

Every number on the page is counted from results.csv when this runs. The page is one file with no outside
scripts, fonts or images, so it can be dropped into any site.
"""
from __future__ import annotations

import html
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import summarize  # noqa: E402

REPO_URL = "https://github.com/dvmarchuk/assemblyai-agent-bench"
PAGE_URL = "https://marchuk.xyz/writing/assemblyai-agent-bench/"
SETUP_TEXT = {
    "A": ("Nothing", "The agent gets only the task."),
    "B": ("Docs pin", "One line in CLAUDE.md: read AssemblyAI's agent instructions page first."),
    "C": ("Docs MCP", "AssemblyAI's docs MCP server."),
    "D": ("Official skill", "AssemblyAI's official skill, commit b28da86 (Dec 14, 2026)."),
    "E": ("Patched skill", "The same skill with my 21 line patch."),
}
TASK_TEXT = {
    "T1": "Transcribe a clip with speaker labels on the newest model",
    "T2": "FastAPI endpoint: upload audio, get the transcript",
    "T3": "Transcribe a clip, then summarize it",
    "T4": "Stream a clip for real time transcription",
}


def count(rows, col, **where) -> tuple[int, int]:
    rs = [r for r in rows if all(r[k] == v for k, v in where.items())]
    return int(sum(summarize.num(r, col) for r in rs)), len(rs)


def frac(pair: tuple[int, int]) -> str:
    return f"{pair[0]} of {pair[1]}"


def cell(pair: tuple[int, int]) -> str:
    part, whole = pair
    if not whole:
        return "<td></td>"
    cls = "ok" if part == whole else ("bad" if part * 2 < whole else "mid")
    return f'<td class="{cls}">{part}/{whole}</td>'


def setup_table(rows, setups) -> str:
    out = ["<table><thead><tr><th>Setup</th><th>What the agent gets</th><th>Passed</th><th>Used newest model</th>"
           "<th>Avg time</th><th>Avg cost</th></tr></thead><tbody>"]
    for s in setups:
        rs = [r for r in rows if r["setup"] == s]
        name, what = SETUP_TEXT[s]
        out.append(f"<tr><td><b>{s}</b> {html.escape(name)}</td><td>{html.escape(what)}</td>"
                   f"{cell(count(rows, 'passed', setup=s))}{cell(count(rows, 'used_newest_model', setup=s))}"
                   f"<td>{sum(summarize.num(r, 'duration_s') for r in rs) / len(rs):.0f} s</td>"
                   f"<td>${sum(summarize.num(r, 'cost_usd') for r in rs) / len(rs):.2f}</td></tr>")
    out.append("</tbody></table>")
    return "\n".join(out)


def task_table(rows, setups, col) -> str:
    out = ["<table><thead><tr><th>Task</th>" + "".join(f"<th>{s}</th>" for s in setups) + "</tr></thead><tbody>"]
    for t in sorted({r["task"] for r in rows}):
        out.append(f"<tr><td><b>{t}</b> {html.escape(TASK_TEXT[t])}</td>"
                   + "".join(cell(count(rows, col, setup=s, task=t)) for s in setups) + "</tr>")
    out.append("</tbody></table>")
    return "\n".join(out)


CSS = """
:root { --bg:#fbfaf7; --fg:#1c1b19; --muted:#6b675f; --line:#e2ded5; --card:#ffffff;
        --ok:#1f7a4d; --okbg:#e5f3ea; --bad:#a3341f; --badbg:#fae6e1; --mid:#8a6100; --midbg:#f8edcf; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#151412; --fg:#eceae4; --muted:#a09b90; --line:#33302b; --card:#1d1c19;
          --ok:#7fd3a4; --okbg:#173326; --bad:#f0a08f; --badbg:#3d1d16; --mid:#e6c56a; --midbg:#3a2f10; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:17px/1.6 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 800px; margin: 0 auto; padding: 48px 20px 80px; }
h1 { font-size: 2.1rem; line-height: 1.2; margin: 0 0 16px; text-wrap: balance; }
h2 { font-size: 1.3rem; margin: 48px 0 12px; }
h3 { font-size: 1.05rem; margin: 28px 0 8px; }
p { margin: 0 0 14px; } .lede { font-size: 1.15rem; } .muted { color: var(--muted); font-size: 0.92rem; }
.tag { display:inline-block; border:1px solid var(--line); border-radius:999px; padding:2px 12px;
       font-size:0.85rem; color:var(--muted); margin-bottom:20px; }
.scroll { overflow-x:auto; margin: 0 0 16px; border:1px solid var(--line); border-radius:10px; background:var(--card); }
table { border-collapse: collapse; width:100%; font-size:0.93rem; font-variant-numeric: tabular-nums; }
th, td { text-align:left; padding:9px 12px; border-bottom:1px solid var(--line); vertical-align:top; }
tr:last-child td { border-bottom:0; } th { color:var(--muted); font-weight:600; font-size:0.82rem; }
td.ok { color:var(--ok); background:var(--okbg); font-weight:600; }
td.bad { color:var(--bad); background:var(--badbg); font-weight:600; }
td.mid { color:var(--mid); background:var(--midbg); font-weight:600; }
pre { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px 14px;
      overflow-x:auto; font-size:0.85rem; line-height:1.5; margin:0 0 14px; }
code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size:0.9em; }
.big { display:flex; gap:14px; flex-wrap:wrap; margin: 22px 0 8px; }
.big div { flex:1 1 200px; background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
.big b { display:block; font-size:1.9rem; line-height:1.15; } .big span { color:var(--muted); font-size:0.9rem; }
a { color: inherit; } footer { margin-top:56px; padding-top:18px; border-top:1px solid var(--line); }
"""


def build(rows) -> str:
    setups = sorted({r["setup"] for r in rows})
    total_pass = count(rows, "passed")
    d_new = count(rows, "used_newest_model", setup="D")
    e_new = count(rows, "used_newest_model", setup="E") if "E" in setups else (0, 0)
    d_old = d_new[1] - d_new[0]
    cost = sum(summarize.num(r, "cost_usd") for r in rows)
    t3_rows = [r for r in rows if r["task"] == "T3"]
    wrap = lambda t: f'<div class="scroll">{t}</div>'

    headline = (f"Claude Code passed {frac(total_pass)} AssemblyAI coding trials. "
                f"With AssemblyAI's official skill, it used an older model in {d_old} of {d_new[1]}.")
    parts = [f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AssemblyAI Agent Bench</title>
<meta name="description" content="{html.escape(headline)}">
<link rel="canonical" href="{PAGE_URL}">
<style>{CSS}</style></head><body><main>
<span class="tag">Independent project, not affiliated with AssemblyAI</span>
<h1>{html.escape(headline)}</h1>
<p class="lede">I ran Claude Code on four real AssemblyAI coding tasks under each agent setup that AssemblyAI
recommends. Every setup produced working code. The official skill was the only one that moved the agent to an
older model, because the skill does not mention STT-3.7, the default model since November 17, 2026.
A 21 line patch to the skill brought the newest model back in {frac(e_new)} trials.</p>
<div class="big">
<div><b>{total_pass[0]}/{total_pass[1]}</b><span>trials passed a check that runs the code and asks the API</span></div>
<div><b>{d_new[0]}/{d_new[1]}</b><span>trials on the newest model with the official skill</span></div>
<div><b>{e_new[0]}/{e_new[1]}</b><span>trials on the newest model with the patched skill</span></div>
</div>
<p class="muted">By Dennis Marchuk. Run on December 22, 2026. Agent: Claude Code, headless, model
<code>claude-sonnet-5-6</code>. {len(rows)} trials, ${cost:.2f} at list price.</p>

<h2>Results by setup</h2>
<p>Each setup ran 4 tasks, 6 trials per task. "Passed" means the program ran and did the job.
"Used newest model" comes from AssemblyAI's own record of the transcript, or from the code for streaming.</p>
{wrap(setup_table(rows, setups))}

<h3>Trials on the newest model, by task</h3>
{wrap(task_table(rows, setups, "used_newest_model"))}
<p>Task T1 asks for "the newest model" in its prompt. There the agent with the official skill checked the live
docs and found STT-3.7 every time. Tasks T2 to T4 do not name a model. There the agent trusted the skill.</p>

<h3>Trials that passed, by task</h3>
{wrap(task_table(rows, setups, "passed"))}
"""]
    def newest(setup_letters, tasks):
        pairs = [count(rows, "used_newest_model", setup=s, task=t) for s in setup_letters for t in tasks]
        return sum(p[0] for p in pairs), sum(p[1] for p in pairs)

    d_pre, d_stream = newest("D", ["T2", "T3"]), newest("D", ["T4"])
    parts.append(FINDINGS.format(d_pre=frac((d_pre[1] - d_pre[0], d_pre[1])),
                                 d_stream=frac((d_stream[1] - d_stream[0], d_stream[1])),
                                 abc_pre=frac(newest("ABC", ["T2", "T3"])),
                                 abc_stream=frac(newest("ABC", ["T4"])),
                                 gw=frac(gateway_errors(t3_rows))))
    if "E" in setups:
        parts.append(f"""<h2>The skill fix, before and after</h2>
<p>Setup E is the official skill with one small patch
(<a href="{REPO_URL}/blob/main/findings/skill.patch"><code>findings/skill.patch</code></a>: 21 lines added,
8 removed). The patch adds STT-3.7 as the model for new code, the current SDK versions, and the polling limit of
60 requests per minute. Every fact in it comes from AssemblyAI's own docs.</p>
{wrap(before_after(rows))}""")
    parts.append(METHOD.format(repo=REPO_URL))
    return "\n".join(parts)


def gateway_errors(t3_rows) -> tuple[int, int]:
    """How many T3 trials saw the gateway's access error, counted from the saved streams in runs/."""
    needle = "does not have access to this LLM Gateway model"
    hit = 0
    for r in t3_rows:
        stream = ROOT / "runs" / r["task"] / r["setup"] / r["trial"] / "stream.jsonl"
        hit += int(stream.exists() and needle in stream.read_text(errors="ignore"))
    return hit, len(t3_rows)


def before_after(rows) -> str:
    out = ["<table><thead><tr><th></th><th>D official skill</th><th>E patched skill</th></tr></thead><tbody>"]
    out.append("<tr><td>Passed</td>" + "".join(cell(count(rows, "passed", setup=s)) for s in "DE") + "</tr>")
    for t in sorted({r["task"] for r in rows}):
        out.append(f"<tr><td>Newest model, {t}</td>"
                   + "".join(cell(count(rows, "used_newest_model", setup=s, task=t)) for s in "DE") + "</tr>")
    out.append("<tr><td><b>Newest model, all tasks</b></td>"
               + "".join(cell(count(rows, "used_newest_model", setup=s)) for s in "DE") + "</tr>")
    for label, col, fmt in (("Avg time", "duration_s", "{:.0f} s"), ("Avg cost", "cost_usd", "${:.2f}")):
        out.append(f"<tr><td>{label}</td>" + "".join(
            "<td>" + fmt.format(sum(summarize.num(r, col) for r in rows if r["setup"] == s)
                                / max(1, len([r for r in rows if r["setup"] == s]))) + "</td>" for s in "DE") + "</tr>")
    out.append("</tbody></table>")
    return "\n".join(out)


FINDINGS = """<h2>Three things the runs showed</h2>
<p>No trial failed, so these are not failures. They are the places where the agent did something worse than it
could have, or lost time.</p>

<h3>1. The official skill gives the agent an older pre-recorded model</h3>
<p>With the skill, {d_pre} trials on tasks T2 and T3 ran on <code>universal-3-5-pro</code>. In setups A to C,
{abc_pre} ran on <code>assemblyai-stt-3-7</code>. The skill says:</p>
<pre>**Pre-recorded/async and Sync STT: use `universal-3-5-pro`.**</pre>
<p>The agent followed it and made no web lookup in any of those trials:</p>
<pre>config = aai.TranscriptionConfig(speech_models=["universal-3-5-pro", "universal-2"],
                                 language_detection=True)</pre>

<h3>2. The same happens for streaming</h3>
<p>With the skill, {d_stream} streaming trials named <code>universal-3-6-pro</code>. In setups A to C,
{abc_stream} named <code>assemblyai-stt-3-7-realtime</code>. Every trial in every setup used the current v3 streaming
endpoint.</p>
<pre>RealTimeParameters(speech_model="universal-3-6-pro", sample_rate=SAMPLE_RATE)</pre>

<h3>3. Every summary trial hit an LLM Gateway access error first</h3>
<p>In {gw} trials of task T3, an LLM Gateway call by the agent returned HTTP 400 before it found a way that works:</p>
<pre>"Your account does not have access to this LLM Gateway model"</pre>
<p>My free account can call 2 of the 67 models that the gateway lists. The agents reached first for a Claude
model, which the official skill also uses in its examples. The error does not say which models are allowed, so
each agent found a working one by trial. Every agent recovered. This may apply to free accounts only.</p>
"""

METHOD = """<h2>How it works</h2>
<p>Each trial starts in a fresh folder with the audio clip and an empty Python environment. Claude Code runs
there headless, with a clean configuration so that none of my own skills or settings can leak in. The prompt,
the agent model, the allowed tools and the dollar cap are the same in every setup. Every setup can reach the web.</p>
<p>The check never trusts the agent's summary. It runs the program, looks for the clip's words in the output,
and asks the AssemblyAI API which model really ran. It also scans the code for a hardcoded key, LeMUR, the old v2
realtime endpoint, deprecated params, and polling loops that break the limit of 60 requests per minute. None of
those appeared in any trial.</p>
<p>Each check is proven on two reference solutions: a correct one that must pass and a wrong one that must fail.</p>

<h2>Limits</h2>
<ul>
<li>One agent, one short English clip, four tasks, six trials per cell. Small differences are noise.</li>
<li>The four tasks are too easy to separate the setups on pass rate. An agent with web access and no help passes
all of them.</li>
<li>For streaming, the model is read from the code, because a streaming session leaves no transcript record.</li>
<li>I found three bugs in my own checks during the run. I fixed them and graded the same saved files again.
The notes file lists each one.</li>
<li>The AssemblyAI account is on the free plan.</li>
</ul>

<footer>
<p><a href="{repo}">Code, prompts, checks and every result row on GitHub</a></p>
<p class="muted">Independent project, not affiliated with AssemblyAI. Built with Claude Code. <a href="https://marchuk.xyz/">marchuk.xyz</a></p>
</footer>
</main></body></html>
"""


def main() -> int:
    rows = summarize.load(ROOT / "results.csv")
    out = ROOT / "page" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(build(rows))
    print(f"wrote {out.relative_to(ROOT)} from {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
