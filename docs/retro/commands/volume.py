"""Size of the repo at HEAD: documentation files and lines versus code and config lines.

Usage: python volume.py "$KAVAL_REPO"
Reads blobs through `git cat-file --batch` (read-only). Docs = tracked files under docs/.
Code = source/config files outside docs/ (extensions below); tests = paths with tests/ or
test_*.py. Lockfiles and root-level markdown are not counted as code.
"""

from __future__ import annotations

import os
import re
import subprocess

from common import git, repo_arg

CODE_EXT = {".py", ".tf", ".sh", ".sql", ".rego", ".hcl", ".tftpl", ".tpl", ".mako",
            ".yaml", ".yml", ".toml", ".json"}
TEST = re.compile(r"(^|/)tests?/|(^|/)test_[^/]*\.py$|_test\.py$")
DOC_DIRS = ["adr", "labs", "journal", "runbooks", "learn", "drills", "postmortems", "releases"]


def line_counts(repo: str, files: list[str]) -> dict[str, int]:
    proc = subprocess.Popen(
        ["git", "-C", repo, "cat-file", "--batch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    assert proc.stdin and proc.stdout
    counts: dict[str, int] = {}
    for path in files:
        proc.stdin.write(f"HEAD:{path}\n".encode())
        proc.stdin.flush()
        size = int(proc.stdout.readline().split()[2])
        data = proc.stdout.read(size)
        proc.stdout.read(1)
        counts[path] = data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
    proc.stdin.close()
    proc.wait()
    return counts


def main() -> None:
    repo = repo_arg()
    files = [f for f in git(repo, "ls-files", "-z").split("\0") if f]
    lines = line_counts(repo, files)
    print(f"tracked files at HEAD={len(files)}")
    for d in DOC_DIRS:
        sel = [f for f in files if f.startswith(f"docs/{d}/")]
        print(f"docs/{d}: files={len(sel)} lines={sum(lines[f] for f in sel)}")
    docs = sum(n for f, n in lines.items() if f.startswith("docs/"))
    code = {f: n for f, n in lines.items()
            if not f.startswith("docs/") and os.path.splitext(f)[1] in CODE_EXT}
    tests = sum(n for f, n in code.items() if TEST.search(f))
    print(f"docs lines={docs}; code+config lines={sum(code.values())}; of which tests={tests}")
    print(f"non-test code+config lines={sum(code.values()) - tests}")
    py = sum(n for f, n in code.items() if f.endswith(".py"))
    py_tests = sum(n for f, n in code.items() if f.endswith(".py") and TEST.search(f))
    print(f"python lines={py}; python test lines={py_tests}; python non-test={py - py_tests}")


if __name__ == "__main__":
    main()
