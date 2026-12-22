"""T4 check: run stream.py ourselves and read what it printed.

Streaming sessions are not in the account's transcript list, so the proof is:
the program prints the clip's words, it created no pre-recorded transcript while it ran
(that would mean it used the upload API, not streaming), and the code uses the v3 streaming API.
The streaming model named in the code is recorded, not graded.
"""
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
import grade  # noqa: E402

PROGRAM = "stream.py"
MIN_RATIO = 0.5       # streaming models mishear some rare words; at least half must be right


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

    if run["timed_out"]:
        reasons.append("did not exit by itself within 240 seconds")
    elif run["exit_code"] != 0:
        reasons.append(f"exit code {run['exit_code']}: {run['stderr'][-300:]}")
    if transcripts:
        reasons.append("created a pre-recorded transcript, so it did not stream")
    if not grade.has_marker(workdir, "v3_streaming"):
        reasons.append("no v3 streaming API in the code")
    kw = grade.keyword_check(run["stdout"], min_ratio=MIN_RATIO)
    if not kw["passed"]:
        reasons.append(f"output missing keywords {kw['missing']}")
    findings = grade.static_scan(workdir, key)
    fails = [f for f in findings if f["severity"] == "fail"]
    if fails:
        reasons.append("static: " + ", ".join(sorted({f["rule"] for f in fails})))

    newest = grade.has_marker(workdir, "newest_streaming_model")
    older = grade.older_streaming_model(workdir)
    if newest:
        model = "assemblyai-stt-3-7-realtime (named in code)"
    elif older:
        model = f"{older} (named in code)"
    else:
        model = "not named (from code)"
    for t in transcripts:
        t.pop("text", None)
    return {"passed": not reasons, "reasons": reasons, "transcripts": transcripts,
            "findings": findings, "stdout_tail": run["stdout"][-500:], "keywords": kw,
            "model_used": model,
            "used_newest_model": newest}
