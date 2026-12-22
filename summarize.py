"""Print the results tables from results.csv.

  python3 summarize.py                # per setup table, then pass counts per task and setup
  python3 summarize.py --failures     # also list every failed trial with its reasons
  python3 summarize.py --estimate     # usage estimate for a full run, from the rows so far

Columns of the per setup table:
  pass rate      trials whose check passed
  pass^N         tasks where every trial passed (N = trials per task)
  newest model   trials where the newest AssemblyAI model really ran (T4: named in the code)
  aid used       trials where the agent really used the setup's aid (B: read the docs page, C: called the MCP server,
                 D and E: used the skill). Not applicable to A.
  false success  trials where the agent said it was done and the check failed
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
SETUP_NAMES = {"A": "A baseline", "B": "B docs pin", "C": "C docs MCP", "D": "D official skill", "E": "E patched skill"}
AID_COLUMN = {"B": "docs_pin_read", "C": "mcp_used", "D": "skill_used", "E": "skill_used"}


def load(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def num(row: dict, col: str) -> float:
    try:
        return float(row.get(col) or 0)
    except ValueError:
        return 0.0


def pct(part: float, whole: float) -> str:
    return f"{round(100 * part / whole)}% ({int(part)}/{int(whole)})" if whole else "n/a"


def table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [max(len(str(c)) for c in col) for col in zip(headers, *rows)]
    line = lambda cells: "| " + " | ".join(str(c).ljust(w) for c, w in zip(cells, widths)) + " |"
    return "\n".join([line(headers), "|" + "|".join("-" * (w + 2) for w in widths) + "|"] + [line(r) for r in rows])


def per_setup(rows: list[dict]) -> str:
    out = []
    for setup in sorted({r["setup"] for r in rows}):
        rs = [r for r in rows if r["setup"] == setup]
        tasks = sorted({r["task"] for r in rs})
        all_pass = sum(1 for t in tasks if all(r["passed"] == "1" for r in rs if r["task"] == t))
        aid = AID_COLUMN.get(setup)
        out.append([
            SETUP_NAMES.get(setup, setup),
            str(len(rs)),
            pct(sum(num(r, "passed") for r in rs), len(rs)),
            f"{all_pass}/{len(tasks)} tasks",
            pct(sum(num(r, "used_newest_model") for r in rs), len(rs)),
            pct(sum(num(r, aid) for r in rs), len(rs)) if aid else "n/a",
            str(int(sum(num(r, "false_success") for r in rs))),
            f"{sum(num(r, 'duration_s') for r in rs) / len(rs):.0f}s",
            f"${sum(num(r, 'cost_usd') for r in rs) / len(rs):.2f}",
        ])
    return table(["setup", "trials", "pass rate", "pass^N", "newest model", "aid used", "false success",
                  "avg time", "avg cost"], out)


def per_task(rows: list[dict], col: str = "passed") -> str:
    """One row per task, one column per setup: how many trials have a 1 in the column."""
    setups = sorted({r["setup"] for r in rows})
    out = []
    for task in sorted({r["task"] for r in rows}):
        cells = [task]
        for s in setups:
            rs = [r for r in rows if r["task"] == task and r["setup"] == s]
            cells.append(f"{int(sum(num(r, col) for r in rs))}/{len(rs)}" if rs else "")
        out.append(cells)
    return table(["task"] + [SETUP_NAMES.get(s, s) for s in setups], out)


def failures(rows: list[dict]) -> str:
    bad = [r for r in rows if r["passed"] != "1"]
    if not bad:
        return "No failed trials."
    return "\n".join(f"- {r['task']}/{r['setup']}/{r['trial']} (said done: {'yes' if r['claimed_success'] == '1' else 'no'}): "
                     f"{r['reasons']}" for r in bad)


def estimate(rows: list[dict], tasks: int, setups: int) -> str:
    """Scale the average trial so far to a full run. One row is a rough guide only."""
    n = len(rows)
    if not n:
        return "No rows yet."
    cost = sum(num(r, "cost_usd") for r in rows) / n
    secs = sum(num(r, "duration_s") for r in rows) / n
    out_tok = sum(num(r, "output_tokens") for r in rows) / n
    in_tok = sum(num(r, "input_tokens") + num(r, "cache_read_tokens") + num(r, "cache_write_tokens") for r in rows) / n
    lines = [f"Average of {n} trial(s) so far: ${cost:.2f}, {secs:.0f}s agent time, "
             f"{in_tok / 1000:.0f}k input tokens (mostly cached), {out_tok / 1000:.1f}k output tokens."]
    body = []
    for trials in (3, 6):
        total = tasks * setups * trials
        body.append([f"{trials} trials", str(total), f"${cost * total:.0f}", f"${cost * total * 0.5:.0f} to ${cost * total * 2:.0f}",
                     f"{(secs + 60) * total / 3600:.1f} h", f"{in_tok * total / 1e6:.1f}M", f"{out_tok * total / 1e6:.2f}M"])
    lines.append(table([f"{tasks} tasks x {setups} setups", "trials total", "cost at list price", "likely range",
                        "wall time", "input tokens", "output tokens"], body))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default=str(ROOT / "results.csv"))
    ap.add_argument("--failures", action="store_true")
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--tasks", type=int, default=4, help="for --estimate: tasks in the full run")
    ap.add_argument("--setups", type=int, default=5, help="for --estimate: setups in the full run (A to E)")
    a = ap.parse_args()
    rows = load(pathlib.Path(a.csv))
    if not rows:
        print("results.csv has no rows yet.")
        return 1
    print(per_setup(rows))
    print()
    print("Trials that passed the check:")
    print(per_task(rows))
    print()
    print("Trials that used the newest model:")
    print(per_task(rows, "used_newest_model"))
    if a.failures:
        print()
        print(failures(rows))
    if a.estimate:
        print()
        print(estimate(rows, a.tasks, a.setups))
    return 0


if __name__ == "__main__":
    sys.exit(main())
