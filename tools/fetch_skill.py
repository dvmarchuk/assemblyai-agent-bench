"""Install AssemblyAI's official skill into setups/D_official_skill at a pinned commit,
and build setups/E_patched_skill from it by applying findings/skill.patch.

Usage: python3 tools/fetch_skill.py [commit]
The skill's files are not committed to this repo (their repo has no license file), so run this once after cloning.
Same result as `npx skills add AssemblyAI/assemblyai-skill` for Claude Code, but pinned and repeatable.
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = "https://github.com/AssemblyAI/assemblyai-skill.git"
PINNED = "b28da866f25ff29aec075ec98676e8cffcb3fc23"   # Dec 14, 2026
DEST = ROOT / "setups" / "D_official_skill" / ".claude" / "skills" / "assemblyai"
PATCHED = ROOT / "setups" / "E_patched_skill" / ".claude" / "skills" / "assemblyai"
PATCH = ROOT / "findings" / "skill.patch"


def main(commit: str) -> int:
    with tempfile.TemporaryDirectory(prefix="aaibench-skill-") as d:
        subprocess.run(["git", "clone", "-q", REPO, d], check=True)
        subprocess.run(["git", "-C", d, "checkout", "-q", commit], check=True)
        if DEST.exists():
            shutil.rmtree(DEST)
        shutil.copytree(pathlib.Path(d) / "skills" / "assemblyai", DEST)
        if PATCH.exists():
            subprocess.run(["git", "-C", d, "apply", str(PATCH)], check=True)
            if PATCHED.exists():
                shutil.rmtree(PATCHED)
            shutil.copytree(pathlib.Path(d) / "skills" / "assemblyai", PATCHED)
            print(f"built {PATCHED.relative_to(ROOT)} from {PATCH.relative_to(ROOT)}")
    (ROOT / "setups" / "D_official_skill.commit").write_text(commit + "\n")
    print(f"installed {DEST.relative_to(ROOT)} at {commit}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else PINNED))
