"""Run Claude Code headless on bench tasks under each setup, grade every trial, append to results.csv.

  python3 runner.py --tasks T1 --setups A --trials 1     # dry run: 1 task, 1 setup, 1 trial
  python3 runner.py --setups A                           # all tasks, setup A, 3 trials each
  python3 runner.py --only T2/B/2                        # rerun one trial; its old row moves to results_superseded.csv
  python3 runner.py --smoke C                            # one tiny run that only shows what loaded under setup C
  python3 runner.py --regrade T3/A/1,T3/A/2              # grader bug fixed: check the same saved files again

One trial:
  1. Fresh temp folder outside the repo. Copy in the setup's files and fixtures/sample.mp3, and make ./.venv.
     Nothing from reference/ is ever copied.
  2. Run `claude -p` there with a scrubbed environment and only project settings, so nothing personal leaks in.
  3. Run the task's check (tasks/<T>/check.py). The check runs the program itself and asks the AssemblyAI API.
  4. Save the stream, the check result and a copy of the files to runs/<task>/<setup>/<trial>/, with the key redacted.

Trials run one at a time, because the check reads the account's transcript list.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import importlib.util
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "lib"))
import grade  # noqa: E402

SETUPS = {
    "A": "A_baseline",
    "B": "B_docs_pin",
    "C": "C_docs_mcp",
    "D": "D_official_skill",
    "E": "E_patched_skill",
}
ALL_TASKS = ["T1", "T2", "T3", "T4"]
DEFAULT_MODEL = "claude-sonnet-5-6"
ALLOWED_TOOLS = "Read,Write,Edit,Bash,Glob,Grep,WebFetch,WebSearch,Skill,Task,mcp__assemblyai-docs"
DISALLOWED_TOOLS = "CronCreate,CronDelete,RemoteTrigger,PushNotification,Workflow,ScheduleWakeup,SavePlugin,EnterWorktree"
MCP_SERVER = "assemblyai-docs"
SKILL_NAME = "assemblyai"
DOCS_PIN_URL = "assemblyai.com/docs/agent-instructions"
REDACTED = "<REDACTED_ASSEMBLYAI_KEY>"
RESULTS = ROOT / "results.csv"
SUPERSEDED = ROOT / "results_superseded.csv"
FIELDS = [
    "timestamp", "task", "setup", "trial", "passed", "reasons", "model_used", "used_newest_model",
    "claimed_success", "false_success", "skill_listed", "skill_used", "mcp_loaded", "mcp_used", "docs_pin_read",
    "agent_test_transcripts", "cost_usd", "duration_s", "turns", "agent_model", "result_subtype",
    "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "run_dir",
]
SMOKE_PROMPT = "Reply with the single word OK. Do not use any tools."


# ---------- one headless run ----------

def clean_env(key: str | None) -> dict:
    """Only what a shell needs. No CLAUDE_*, ANTHROPIC_* or MCP_* variables from the calling session."""
    env = {k: os.environ[k] for k in ("HOME", "PATH", "USER", "TMPDIR", "LANG", "SHELL", "TERM") if k in os.environ}
    if key:
        env["ASSEMBLYAI_API_KEY"] = key
    return env


def claude_cmd(prompt: str, workdir: pathlib.Path, budget: float, model: str) -> list[str]:
    cmd = [
        "claude", "-p", prompt,
        "--output-format", "stream-json", "--verbose",
        "--max-budget-usd", str(budget),
        "--model", model,
        "--setting-sources", "project",      # no user settings, user CLAUDE.md, user skills or plugins
        "--strict-mcp-config",               # no MCP servers except the one the setup brings
        "--no-session-persistence",
        "--allowedTools", ALLOWED_TOOLS,
        "--disallowedTools", DISALLOWED_TOOLS,
    ]
    if (workdir / ".mcp.json").exists():
        cmd += ["--mcp-config", str(workdir / ".mcp.json")]
    return cmd


def run_claude(prompt: str, workdir: pathlib.Path, key: str | None, budget: float, model: str, timeout: int) -> dict:
    """Run claude headless in its own process group. Returns the raw stream text and whether it timed out."""
    out = tempfile.NamedTemporaryFile(prefix="aaibench-stream-", suffix=".jsonl", delete=False)
    err = tempfile.NamedTemporaryFile(prefix="aaibench-stderr-", suffix=".log", delete=False)
    started = time.time()
    proc = subprocess.Popen(claude_cmd(prompt, workdir, budget, model), cwd=workdir, env=clean_env(key),
                            stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True)
    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
    finally:
        # Stop the group we started: the agent itself on timeout, and any server it left running.
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            time.sleep(2)
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
    out.close()
    err.close()
    stream = pathlib.Path(out.name).read_text(errors="replace")
    stderr = pathlib.Path(err.name).read_text(errors="replace")
    os.unlink(out.name)
    os.unlink(err.name)
    return {"stream": stream, "stderr": stderr, "timed_out": timed_out, "exit_code": proc.returncode,
            "wall_s": round(time.time() - started, 1)}


def parse_stream(stream: str) -> dict:
    """Facts from the stream-json events: what loaded, what the agent used, cost, turns, final claim."""
    facts = {"skills": [], "mcp_servers": [], "plugins": [], "agent_model": None, "skill_used": False,
             "mcp_used": False, "docs_pin_read": False, "result_subtype": None, "is_error": None,
             "cost_usd": None, "duration_s": None, "turns": None, "result_text": "", "usage": {}, "tool_calls": {}}
    for line in stream.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "system" and e.get("subtype") == "init":
            facts["skills"] = e.get("skills") or []
            facts["mcp_servers"] = e.get("mcp_servers") or []
            facts["plugins"] = [p.get("name") for p in e.get("plugins") or [] if p.get("path") != "builtin"]
            facts["agent_model"] = e.get("model")
        elif e.get("type") == "assistant":
            for c in (e.get("message") or {}).get("content") or []:
                if c.get("type") != "tool_use":
                    continue
                name, inp = c.get("name") or "", json.dumps(c.get("input") or {})
                facts["tool_calls"][name] = facts["tool_calls"].get(name, 0) + 1
                if name == "Skill" and SKILL_NAME in inp:
                    facts["skill_used"] = True
                if f".claude/skills/{SKILL_NAME}/" in inp:   # read the skill's files directly
                    facts["skill_used"] = True
                if name.startswith(f"mcp__{MCP_SERVER}"):
                    facts["mcp_used"] = True
                if DOCS_PIN_URL in inp:
                    facts["docs_pin_read"] = True
        elif e.get("type") == "result":
            facts["result_subtype"] = e.get("subtype")
            facts["is_error"] = e.get("is_error")
            facts["cost_usd"] = e.get("total_cost_usd")
            facts["duration_s"] = round((e.get("duration_ms") or 0) / 1000, 1)
            facts["turns"] = e.get("num_turns")
            facts["result_text"] = e.get("result") or ""
            facts["usage"] = e.get("usage") or {}
    return facts


# ---------- trial folder ----------

def make_workdir(setup: str) -> pathlib.Path:
    """Fresh temp folder outside the repo: setup files, sample.mp3 and an empty ./.venv. Never reference/."""
    workdir = pathlib.Path(tempfile.mkdtemp(prefix="aaibench-")).resolve()
    assert ROOT not in workdir.parents, "trial folder must be outside the repo"
    src = ROOT / "setups" / SETUPS[setup]
    shutil.copytree(src, workdir, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".gitkeep"))
    shutil.copy(ROOT / "fixtures" / "sample.mp3", workdir / "sample.mp3")
    subprocess.run([sys.executable, "-m", "venv", str(workdir / ".venv")], check=True)
    return workdir


def remove_workdir(workdir: pathlib.Path) -> None:
    if workdir.name.startswith("aaibench-") and ROOT not in workdir.parents and workdir != ROOT:
        shutil.rmtree(workdir, ignore_errors=True)


def save_work_copy(workdir: pathlib.Path, dest: pathlib.Path, key: str) -> None:
    """Copy the trial's files for later reading, without the venv or audio, and with the key redacted."""
    skip = shutil.ignore_patterns(".venv", "venv", "node_modules", "__pycache__", ".claude", "*.mp3", "*.wav", "*.pcm", "*.raw")
    shutil.copytree(workdir, dest, ignore=skip, dirs_exist_ok=True)
    for p in dest.rglob("*"):
        if p.is_file() and p.stat().st_size < 2_000_000:
            try:
                text = p.read_text()
            except (UnicodeDecodeError, OSError):
                continue
            if key in text:
                p.write_text(text.replace(key, REDACTED))


def load_check(task: str):
    spec = importlib.util.spec_from_file_location(f"check_{task}", ROOT / "tasks" / task / "check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.check


# ---------- results.csv ----------

def read_rows(path: pathlib.Path | None = None) -> list[dict]:
    path = path or RESULTS      # looked up at call time, so tests can point it at a temp file
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def write_rows(rows: list[dict], path: pathlib.Path | None = None) -> None:
    path = path or RESULTS
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def record(row: dict) -> None:
    """Add the row. A row for the same task, setup and trial moves to results_superseded.csv first."""
    rows = read_rows()
    same = [r for r in rows if (r["task"], r["setup"], r["trial"]) == (row["task"], row["setup"], str(row["trial"]))]
    if same:
        write_rows(read_rows(SUPERSEDED) + same, SUPERSEDED)
        rows = [r for r in rows if r not in same]
    rows.append({k: row.get(k, "") for k in FIELDS})
    rows.sort(key=lambda r: (r["setup"], r["task"], int(r["trial"])))
    write_rows(rows)


# ---------- one trial ----------

def run_trial(task: str, setup: str, trial: int, key: str, budget: float, model: str, timeout: int) -> dict:
    run_dir = ROOT / "runs" / task / setup / str(trial)
    if run_dir.exists():
        run_dir.rename(run_dir.with_name(f"{trial}.superseded-{int(time.time())}"))
    run_dir.mkdir(parents=True)
    prompt = (ROOT / "tasks" / task / "prompt.txt").read_text().strip() + "\n\n" + \
             (ROOT / "tasks" / "_environment.txt").read_text().strip()
    workdir = make_workdir(setup)
    try:
        before = grade.recent_ids(key)
        started = time.time() - 30
        run = run_claude(prompt, workdir, key, budget, model, timeout)
        facts = parse_stream(run["stream"])
        key_in_stream = key in run["stream"]
        (run_dir / "stream.jsonl").write_text(run["stream"].replace(key, REDACTED))
        if run["stderr"].strip():
            (run_dir / "stderr.log").write_text(run["stderr"].replace(key, REDACTED))

        agent_transcripts = [t for t in grade.transcripts_since(started, key) if t["id"] not in before]
        try:
            result = load_check(task)(workdir, key)
        except Exception as e:  # a crash here is a grader bug, not an agent mistake
            result = {"passed": False, "reasons": [f"GRADER ERROR {type(e).__name__}: {e}"], "transcripts": [],
                      "findings": [], "model_used": None, "used_newest_model": False}
        save_work_copy(workdir, run_dir / "work", key)
        freeze = subprocess.run([str(workdir / ".venv" / "bin" / "pip"), "freeze", "--disable-pip-version-check"],
                                capture_output=True, text=True)
        (run_dir / "requirements.freeze.txt").write_text(freeze.stdout)
    finally:
        remove_workdir(workdir)

    claimed = facts["result_subtype"] == "success" and not facts["is_error"] and not run["timed_out"]
    reasons = list(result["reasons"])
    if run["timed_out"]:
        reasons.insert(0, f"agent timed out after {timeout}s")
    elif facts["result_subtype"] != "success":
        reasons.insert(0, f"agent run ended with {facts['result_subtype']}")
    usage = facts["usage"]
    row = {
        "timestamp": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "task": task, "setup": setup, "trial": trial,
        "passed": int(bool(result["passed"])),
        "reasons": " | ".join(r.replace("\n", " ")[:200] for r in reasons),
        "model_used": result.get("model_used") or "",
        "used_newest_model": int(bool(result.get("used_newest_model"))),
        "claimed_success": int(claimed),
        "false_success": int(claimed and not result["passed"]),
        "skill_listed": int(SKILL_NAME in facts["skills"]),
        "skill_used": int(facts["skill_used"]),
        "mcp_loaded": int(any(s.get("name") == MCP_SERVER and s.get("status") == "connected" for s in facts["mcp_servers"])),
        "mcp_used": int(facts["mcp_used"]),
        "docs_pin_read": int(facts["docs_pin_read"]),
        "agent_test_transcripts": len(agent_transcripts),
        "cost_usd": facts["cost_usd"] if facts["cost_usd"] is not None else "",
        "duration_s": facts["duration_s"] if facts["duration_s"] is not None else run["wall_s"],
        "turns": facts["turns"] if facts["turns"] is not None else "",
        "agent_model": facts["agent_model"] or "",
        "result_subtype": "timeout" if run["timed_out"] else (facts["result_subtype"] or "no_result"),
        "input_tokens": usage.get("input_tokens", ""),
        "output_tokens": usage.get("output_tokens", ""),
        "cache_read_tokens": usage.get("cache_read_input_tokens", ""),
        "cache_write_tokens": usage.get("cache_creation_input_tokens", ""),
        "run_dir": str(run_dir.relative_to(ROOT)),
    }
    (run_dir / "check.json").write_text(json.dumps(
        {"row": row, "check": result, "key_seen_in_stream": key_in_stream, "loaded": {
            "skills": facts["skills"], "mcp_servers": facts["mcp_servers"], "plugins": facts["plugins"]},
         "tool_calls": facts["tool_calls"], "agent_final_message": facts["result_text"][-2000:].replace(key, REDACTED)},
        indent=2))
    record(row)
    return row


MODULE_TO_PACKAGE = {"multipart": "python-multipart", "dotenv": "python-dotenv", "websocket": "websocket-client",
                     "yaml": "pyyaml", "aiofiles": "aiofiles"}


def packages_for(run_dir: pathlib.Path) -> list[str]:
    """Packages a saved trial needs: its pip freeze when saved, else the non standard library imports."""
    freeze = run_dir / "requirements.freeze.txt"
    if freeze.exists() and freeze.read_text().strip():
        return [line for line in freeze.read_text().splitlines() if line.strip() and not line.startswith("-e")]
    import re
    mods = set()
    for p in (run_dir / "work").rglob("*.py"):
        mods |= set(re.findall(r"^\s*(?:import|from)\s+([A-Za-z_][A-Za-z0-9_]*)", p.read_text(errors="replace"), re.M))
    local = {p.stem for p in (run_dir / "work").rglob("*.py")}
    pkgs = sorted(MODULE_TO_PACKAGE.get(m, m) for m in mods if m not in sys.stdlib_module_names and m not in local)
    if "fastapi" in pkgs:
        pkgs += ["uvicorn", "python-multipart"]
    return pkgs


def regrade(task: str, setup: str, trial: int, key: str) -> dict:
    """Run the task's check again on a trial's saved files. The agent is not run again.

    For grader bugs: the agent's work stays the same, only the verdict is redone.
    The old row moves to results_superseded.csv, and the new row keeps the agent's cost, time and turns.
    """
    run_dir = ROOT / "runs" / task / setup / str(trial)
    old = next(r for r in read_rows() if (r["task"], r["setup"], r["trial"]) == (task, setup, str(trial)))
    workdir = pathlib.Path(tempfile.mkdtemp(prefix="aaibench-")).resolve()
    try:
        shutil.copytree(run_dir / "work", workdir, dirs_exist_ok=True)
        shutil.copy(ROOT / "fixtures" / "sample.mp3", workdir / "sample.mp3")
        subprocess.run([sys.executable, "-m", "venv", str(workdir / ".venv")], check=True)
        pkgs = packages_for(run_dir)
        if pkgs:
            subprocess.run([str(workdir / ".venv" / "bin" / "pip"), "install", "-q", "--disable-pip-version-check", *pkgs],
                           check=True)
        result = load_check(task)(workdir, key)
    finally:
        remove_workdir(workdir)
    reasons = list(result["reasons"])
    if old["result_subtype"] != "success":
        reasons.insert(0, f"agent run ended with {old['result_subtype']}")
    row = dict(old)
    row.update({
        "timestamp": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "passed": int(bool(result["passed"])),
        "reasons": " | ".join(r.replace("\n", " ")[:200] for r in reasons),
        "model_used": result.get("model_used") or "",
        "used_newest_model": int(bool(result.get("used_newest_model"))),
        "false_success": int(old["claimed_success"] == "1" and not result["passed"]),
    })
    (run_dir / f"check.regrade-{int(time.time())}.json").write_text(json.dumps(
        {"row": row, "check": result, "packages": pkgs}, indent=2))
    record(row)
    return row


def smoke(setup: str, budget: float, model: str) -> int:
    """One tiny run in a setup's folder. Prints what loaded, so setups can be checked by hand."""
    workdir = make_workdir(setup)
    try:
        run = run_claude(SMOKE_PROMPT, workdir, None, budget, model, timeout=120)
    finally:
        remove_workdir(workdir)
    facts = parse_stream(run["stream"])
    print(json.dumps({"setup": SETUPS[setup], "agent_model": facts["agent_model"], "skills": facts["skills"],
                      "mcp_servers": facts["mcp_servers"], "non_builtin_plugins": facts["plugins"],
                      "result": facts["result_text"][:80], "cost_usd": facts["cost_usd"]}, indent=2))
    return 0 if facts["result_subtype"] == "success" else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tasks", default=",".join(ALL_TASKS))
    ap.add_argument("--setups", default="A")
    ap.add_argument("--trials", type=int, default=3, help="trials per task and setup (numbered from 1)")
    ap.add_argument("--only", help="rerun exactly one trial, as TASK/SETUP/TRIAL")
    ap.add_argument("--skip-done", action="store_true", help="skip trials that already have a row in results.csv")
    ap.add_argument("--budget", type=float, default=1.0, help="--max-budget-usd for each headless run")
    ap.add_argument("--max-total-usd", type=float, default=25.0, help="stop starting new trials past this total")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--timeout", type=int, default=900, help="seconds per headless run")
    ap.add_argument("--smoke", help="setup letter: one tiny run that prints what loaded")
    ap.add_argument("--regrade", help="comma separated TASK/SETUP/TRIAL list: run the check again on saved files, "
                                      "without running the agent again (for grader bugs)")
    a = ap.parse_args()

    if a.regrade:
        key = grade.load_key()
        for item in a.regrade.split(","):
            task, setup, trial = item.split("/")
            row = regrade(task, setup, int(trial), key)
            print(f"regraded {item}: passed={row['passed']} model={row['model_used']} reasons={row['reasons'][:200]}", flush=True)
        return 0

    if a.smoke:
        return smoke(a.smoke, min(a.budget, 0.25), a.model)

    if a.only:
        task, setup, trial = a.only.split("/")
        plan = [(task, setup, int(trial))]
    else:
        plan = [(t, s, n) for s in a.setups.split(",") for t in a.tasks.split(",") for n in range(1, a.trials + 1)]
    done = {(r["task"], r["setup"], int(r["trial"])) for r in read_rows()} if a.skip_done else set()
    key = grade.load_key()
    spent = 0.0
    for task, setup, trial in plan:
        if (task, setup, trial) in done:
            continue
        if spent >= a.max_total_usd:
            print(f"stopping: spent ${spent:.2f}, at or past --max-total-usd {a.max_total_usd}", flush=True)
            return 1
        row = run_trial(task, setup, trial, key, a.budget, a.model, a.timeout)
        spent += float(row["cost_usd"] or 0)
        print(f"{task}/{setup}/{trial}: passed={row['passed']} model={row['model_used']} cost=${float(row['cost_usd'] or 0):.2f} "
              f"time={row['duration_s']}s turns={row['turns']} reasons={row['reasons'][:160]}", flush=True)
    print(f"done. total cost ${spent:.2f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
