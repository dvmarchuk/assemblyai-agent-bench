"""Offline tests for runner.py and summarize.py: python3 -m unittest discover -s tests"""
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import runner  # noqa: E402
import summarize  # noqa: E402

FAKE_KEY = "0123456789abcdef0123456789abcdef"


def stream(*events):
    return "\n".join(json.dumps(e) for e in events)


INIT = {"type": "system", "subtype": "init", "model": "claude-sonnet-5-6", "skills": ["dataviz", "assemblyai"],
        "mcp_servers": [{"name": "assemblyai-docs", "status": "connected"}],
        "plugins": [{"name": "cc-plugin-privacy", "path": "builtin"}]}
RESULT = {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.42, "duration_ms": 61000,
          "num_turns": 9, "result": "Done.", "usage": {"input_tokens": 10, "output_tokens": 2000}}


def tool(name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}


class ParseStream(unittest.TestCase):
    def test_init_and_result(self):
        f = runner.parse_stream(stream(INIT, RESULT))
        self.assertEqual((f["agent_model"], f["cost_usd"], f["turns"], f["duration_s"]), ("claude-sonnet-5-6", 0.42, 9, 61.0))
        self.assertIn("assemblyai", f["skills"])
        self.assertEqual(f["plugins"], [])          # built in plugins are not a leak
        self.assertFalse(f["skill_used"] or f["mcp_used"] or f["docs_pin_read"])

    def test_aid_use_is_seen(self):
        f = runner.parse_stream(stream(
            INIT, tool("Skill", skill="assemblyai"), tool("mcp__assemblyai-docs__search", query="streaming"),
            tool("Bash", command="curl -s https://www.assemblyai.com/docs/agent-instructions.md"), RESULT))
        self.assertTrue(f["skill_used"] and f["mcp_used"] and f["docs_pin_read"])
        self.assertEqual(f["tool_calls"]["Bash"], 1)

    def test_reading_skill_files_counts_as_use(self):
        f = runner.parse_stream(stream(INIT, tool("Read", file_path="/x/.claude/skills/assemblyai/SKILL.md"), RESULT))
        self.assertTrue(f["skill_used"])

    def test_broken_lines_are_skipped(self):
        f = runner.parse_stream("not json\n" + stream(RESULT))
        self.assertEqual(f["result_subtype"], "success")


class CleanEnv(unittest.TestCase):
    def test_no_claude_or_anthropic_variables(self):
        import os
        os.environ["CLAUDE_CODE_TEST_LEAK"] = "1"
        try:
            env = runner.clean_env(FAKE_KEY)
        finally:
            del os.environ["CLAUDE_CODE_TEST_LEAK"]
        self.assertFalse([k for k in env if k.startswith(("CLAUDE", "ANTHROPIC", "MCP"))])
        self.assertEqual(env["ASSEMBLYAI_API_KEY"], FAKE_KEY)


class Command(unittest.TestCase):
    def test_budget_and_isolation_flags_always_set(self):
        with tempfile.TemporaryDirectory() as d:
            cmd = runner.claude_cmd("hi", pathlib.Path(d), 1.0, "m")
            for flag in ("--max-budget-usd", "--strict-mcp-config", "--setting-sources"):
                self.assertIn(flag, cmd)
            self.assertNotIn("--mcp-config", cmd)
            (pathlib.Path(d) / ".mcp.json").write_text("{}")
            self.assertIn("--mcp-config", runner.claude_cmd("hi", pathlib.Path(d), 1.0, "m"))


class WorkCopy(unittest.TestCase):
    def test_key_is_redacted_and_venv_skipped(self):
        with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as dst:
            s = pathlib.Path(src)
            (s / "transcribe.py").write_text(f'KEY = "{FAKE_KEY}"')
            (s / ".venv").mkdir()
            (s / ".venv" / "x.py").write_text("x")
            (s / "sample.mp3").write_bytes(b"\x00")
            dest = pathlib.Path(dst) / "work"
            runner.save_work_copy(s, dest, FAKE_KEY)
            self.assertNotIn(FAKE_KEY, (dest / "transcribe.py").read_text())
            self.assertFalse((dest / ".venv").exists() or (dest / "sample.mp3").exists())


class Setups(unittest.TestCase):
    def test_reference_solutions_never_reach_a_trial_folder(self):
        names = {p.name for p in (ROOT / "reference").rglob("*.py")}
        for folder in (ROOT / "setups").iterdir():
            if folder.is_dir():
                self.assertFalse(names & {p.name for p in folder.rglob("*") if p.is_file()}, folder.name)


class Record(unittest.TestCase):
    def test_rerun_replaces_row_and_keeps_the_old_one(self):
        with tempfile.TemporaryDirectory() as d:
            old = (runner.RESULTS, runner.SUPERSEDED)
            runner.RESULTS, runner.SUPERSEDED = pathlib.Path(d) / "r.csv", pathlib.Path(d) / "s.csv"
            try:
                runner.record({"task": "T1", "setup": "A", "trial": 1, "passed": 0})
                runner.record({"task": "T1", "setup": "A", "trial": 2, "passed": 1})
                runner.record({"task": "T1", "setup": "A", "trial": 1, "passed": 1})
                rows = runner.read_rows()
                self.assertEqual([(r["trial"], r["passed"]) for r in rows], [("1", "1"), ("2", "1")])
                self.assertEqual([r["passed"] for r in runner.read_rows(runner.SUPERSEDED)], ["0"])
            finally:
                runner.RESULTS, runner.SUPERSEDED = old


class Summary(unittest.TestCase):
    ROWS = [
        {"task": "T1", "setup": "A", "trial": "1", "passed": "1", "used_newest_model": "1", "false_success": "0", "duration_s": "60", "cost_usd": "0.5"},
        {"task": "T1", "setup": "A", "trial": "2", "passed": "0", "used_newest_model": "0", "false_success": "1", "duration_s": "100", "cost_usd": "0.7"},
        {"task": "T2", "setup": "A", "trial": "1", "passed": "1", "used_newest_model": "1", "false_success": "0", "duration_s": "80", "cost_usd": "0.6"},
        {"task": "T1", "setup": "D", "trial": "1", "passed": "1", "used_newest_model": "0", "false_success": "0", "duration_s": "50", "cost_usd": "0.4", "skill_used": "1"},
    ]

    def test_per_setup_numbers(self):
        text = summarize.per_setup(self.ROWS)
        a = next(line for line in text.splitlines() if "A baseline" in line)
        self.assertIn("67% (2/3)", a)       # pass rate
        self.assertIn("1/2 tasks", a)       # only T2 passed every trial
        self.assertIn("$0.60", a)
        d = next(line for line in text.splitlines() if "D official skill" in line)
        self.assertIn("100% (1/1)", d)

    def test_per_task_grid(self):
        text = summarize.per_task(self.ROWS)
        self.assertIn("1/2", next(line for line in text.splitlines() if line.startswith("| T1")))

    def test_per_task_grid_for_newest_model(self):
        text = summarize.per_task(self.ROWS, "used_newest_model")
        t1 = next(line for line in text.splitlines() if line.startswith("| T1"))
        self.assertIn("1/2", t1)   # setup A
        self.assertIn("0/1", t1)   # setup D


if __name__ == "__main__":
    unittest.main()
