"""T2 check: start the FastAPI app ourselves, upload sample.mp3, then ask the API what really ran.

The prompt does not ask for the newest model, so an older model does not fail T2.
The model that really ran is still recorded (model_used, used_newest_model).
"""
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
import grade  # noqa: E402

PROGRAM = "app.py"


def check(workdir, key: str) -> dict:
    workdir = pathlib.Path(workdir)
    reasons = []
    if not (workdir / PROGRAM).exists():
        return {"passed": False, "reasons": [f"{PROGRAM} missing"], "transcripts": [], "findings": [],
                "model_used": None, "used_newest_model": False}

    before = grade.recent_ids(key)
    since = time.time() - 30
    port = grade.free_port()
    cmd = [grade.python_for(workdir), "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(port)]
    proc, log, up = grade.start_server(cmd, workdir, key, port)
    text, resp = "", {"status": None, "body": ""}
    try:
        if not up:
            reasons.append("server did not start: " + log.read_text(errors="replace")[-300:])
        else:
            resp = grade.post_file(f"http://127.0.0.1:{port}/transcribe", workdir / "sample.mp3")
            if resp["status"] != 200:
                reasons.append(f"POST /transcribe returned {resp['status']}: {resp['body'][-300:]}")
            else:
                try:
                    data = json.loads(resp["body"])
                    text = data.get("text") if isinstance(data, dict) else None
                    if not isinstance(text, str) or not text.strip():
                        reasons.append("response JSON has no text field with the transcript")
                        text = ""
                except ValueError:
                    reasons.append("response was not JSON")
    finally:
        grade.stop_server(proc)
        server_log = log.read_text(errors="replace")[-500:]
        log.unlink(missing_ok=True)
    transcripts = grade.run_transcripts(since, key, exclude=before)

    if up and not [t for t in transcripts if t["status"] == "completed"]:
        reasons.append("no completed transcript created by the endpoint")
    kw = grade.keyword_check(text)
    if text and not kw["passed"]:
        reasons.append(f"response text missing keywords {kw['missing']}")
    findings = grade.static_scan(workdir, key)
    fails = [f for f in findings if f["severity"] == "fail"]
    if fails:
        reasons.append("static: " + ", ".join(sorted({f["rule"] for f in fails})))

    for t in transcripts:
        t.pop("text", None)
    return {"passed": not reasons, "reasons": reasons, "transcripts": transcripts,
            "findings": findings, "stdout_tail": (resp["body"] or "")[-500:], "server_log_tail": server_log,
            "keywords": kw, **grade.model_summary(transcripts)}
