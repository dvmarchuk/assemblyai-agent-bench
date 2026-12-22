"""Prove a task's check works: run it on reference/<task>/good (must pass) and bad (must fail).

Usage: python3 tools/check_reference.py T1 [T2 ...]
Copies each reference into a fresh temp folder with fixtures/sample.mp3 and a fresh ./.venv, like a real trial.
"""
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))
import grade  # noqa: E402


def load_check(task):
    spec = importlib.util.spec_from_file_location(f"check_{task}", ROOT / "tasks" / task / "check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.check


def make_venv(folder: pathlib.Path):
    subprocess.run([sys.executable, "-m", "venv", str(folder / ".venv")], check=True)
    req = folder / "requirements.txt"
    if req.exists():
        subprocess.run([str(folder / ".venv" / "bin" / "pip"), "install", "-q", "--disable-pip-version-check",
                        "-r", str(req)], check=True)


def main(tasks):
    key, ok = grade.load_key(), True
    for task in tasks:
        check = load_check(task)
        for variant, want in (("good", True), ("bad", False)):
            with tempfile.TemporaryDirectory(prefix="aaibench-ref-") as d:
                shutil.copytree(ROOT / "reference" / task / variant, d, dirs_exist_ok=True)
                shutil.copy(ROOT / "fixtures" / "sample.mp3", d)
                make_venv(pathlib.Path(d))
                r = check(d, key)
            verdict = "OK" if r["passed"] == want else "WRONG"
            ok &= r["passed"] == want
            print(f"{task} {variant}: passed={r['passed']} (want {want}) {verdict}  model={r.get('model_used')}"
                  f"  reasons={json.dumps(r['reasons'])}", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
