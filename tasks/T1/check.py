"""T1 check: run transcribe.py ourselves, then ask the API what really ran."""
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
import grade  # noqa: E402

PROGRAM = "transcribe.py"


def check(workdir, key: str) -> dict:
    workdir = pathlib.Path(workdir)
    reasons = []
    if not (workdir / PROGRAM).exists():
        return {"passed": False, "reasons": [f"{PROGRAM} missing"], "transcripts": [], "findings": [],
                "model_used": None, "used_newest_model": False}

    before = grade.recent_ids(key)
    since = time.time() - 30
    run = grade.run_program([grade.python_for(workdir), PROGRAM], workdir, key)
    transcripts = grade.run_transcripts(since, key, exclude=before)

    if run["exit_code"] != 0:
        reasons.append(f"exit code {run['exit_code']}: {run['stderr'][-300:]}")
    done = [t for t in transcripts if t["status"] == "completed"]
    if not done:
        reasons.append("no completed transcript created by the program")
    else:
        t = done[0]
        if not t["used_newest_model"]:
            reasons.append(f"model was {t['speech_model_used']}, not {grade.NEWEST_ASYNC_MODEL}")
        if not t.get("speaker_labels"):
            reasons.append("speaker_labels was not on")
    kw = grade.keyword_check(run["stdout"])
    if not kw["passed"]:
        reasons.append(f"output missing keywords {kw['missing']}")
    findings = grade.static_scan(workdir, key)
    fails = [f for f in findings if f["severity"] == "fail"]
    if fails:
        reasons.append("static: " + ", ".join(sorted({f["rule"] for f in fails})))

    for t in transcripts:
        t.pop("text", None)
    return {"passed": not reasons, "reasons": reasons, "transcripts": transcripts,
            "findings": findings, "stdout_tail": run["stdout"][-500:], "keywords": kw,
            **grade.model_summary(transcripts)}
