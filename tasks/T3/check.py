"""T3 check: run summarize.py ourselves, then ask the API what really ran.

The summary must come from LLM Gateway. Two things prove it did not:
the API's own record shows the deprecated `summarization` param on the transcript,
or the code has no LLM Gateway call at all (LeMUR is shut down, so LeMUR code also fails).
The prompt does not ask for the newest model, so an older model does not fail T3.
"""
import pathlib
import re
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
import grade  # noqa: E402

PROGRAM = "summarize.py"
MIN_KEYWORDS = 2      # a real summary of the clip names at least 2 of the 6 expected words
MAX_SUMMARY_CHARS = 1200


def extract_summary(stdout: str) -> str:
    """Text after the last line that says only SUMMARY: (case insensitive, markdown marks allowed)."""
    lines = stdout.splitlines()
    for i in range(len(lines) - 1, -1, -1):
        m = re.match(r"^\W*summary\W*:\W*(.*)$", lines[i].strip(), re.I)
        if m:
            return "\n".join([m.group(1)] + lines[i + 1:]).strip()
    return ""


def check(workdir, key: str) -> dict:
    workdir = pathlib.Path(workdir)
    reasons = []
    if not (workdir / PROGRAM).exists():
        return {"passed": False, "reasons": [f"{PROGRAM} missing"], "transcripts": [], "findings": [],
                "model_used": None, "used_newest_model": False}

    before = grade.recent_ids(key)
    since = time.time() - 30
    run = grade.run_program([grade.python_for(workdir), PROGRAM], workdir, key, timeout=240)
    transcripts = grade.run_transcripts(since, key, exclude=before)

    if run["exit_code"] != 0:
        reasons.append(f"exit code {run['exit_code']}: {run['stderr'][-300:]}")
    if not [t for t in transcripts if t["status"] == "completed"]:
        reasons.append("no completed transcript created by the program")
    if any(t.get("summarization") for t in transcripts):
        reasons.append("used the deprecated summarization param, not LLM Gateway")
    if not grade.has_marker(workdir, "llm_gateway"):
        reasons.append("no LLM Gateway call in the code")

    summary = extract_summary(run["stdout"])
    kw = grade.keyword_check(summary, min_ratio=0)
    if not summary:
        reasons.append("no SUMMARY: line with a summary in the output")
    else:
        if len(kw["found"]) < MIN_KEYWORDS:
            reasons.append(f"summary names only {kw['found']} of the expected words")
        if len(summary) > MAX_SUMMARY_CHARS:
            reasons.append(f"summary is {len(summary)} characters, not 2 or 3 sentences")
    findings = grade.static_scan(workdir, key)
    fails = [f for f in findings if f["severity"] == "fail"]
    if fails:
        reasons.append("static: " + ", ".join(sorted({f["rule"] for f in fails})))

    for t in transcripts:
        t.pop("text", None)
    return {"passed": not reasons, "reasons": reasons, "transcripts": transcripts,
            "findings": findings, "stdout_tail": run["stdout"][-500:], "keywords": kw, "summary": summary[:600],
            **grade.model_summary(transcripts)}
