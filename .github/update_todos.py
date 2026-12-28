#!/usr/bin/env python3
"""Synchronize README TODO entries for files changed since main.

The existing README TODO list is the baseline. Only entries belonging to
Python files changed between main and the current dev HEAD are replaced.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
TITLE = "### 📝 Complete TODO List"
ENTRY_RE = re.compile(r"^- \[ \] \*\*(.+):(\d+)\*\* - (.*)$")
TODO_RE = re.compile(r"#\s*TODO\b(.*)")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def extract_todos(path):
    todos = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        match = TODO_RE.search(line)
        if not match:
            continue
        description = match.group(1).strip()
        if description.startswith(":"):
            description = description[1:].strip()
        if not description:
            continue
        todos.append((str(path.relative_to(ROOT)), lineno, description))
    return todos


def main():
    base = git("merge-base", "origin/main", "HEAD")
    changed = git("diff", "--name-only", base, "HEAD", "--", "*.py").splitlines()
    changed = [p for p in changed if p.endswith(".py") and not p.startswith(".github/")]
    print("Changed Python files:", changed)

    text = README.read_text(encoding="utf-8")
    lines = text.splitlines()
    title_idx = lines.index(TITLE)
    next_heading = None
    for i in range(title_idx + 1, len(lines)):
        if lines[i].startswith("## "):
            next_heading = i
            break
    if next_heading is None:
        raise RuntimeError("Could not find heading after TODO section")

    body = lines[title_idx + 1:next_heading]
    leading = []
    trailing = []
    entries = []
    other = []
    seen_content = False
    for line in body:
        if not line.strip():
            if not seen_content:
                leading.append(line)
            else:
                trailing.append(line)
            continue
        seen_content = True
        trailing = []
        match = ENTRY_RE.match(line)
        if match:
            path, lineno, description = match.groups()
            entries.append((path, int(lineno), line, description))
        else:
            other.append(line)

    print("Baseline TODO entries:", len(entries))
    if other:
        print("Unrecognized non-blank lines in TODO section:", other)

    changed_set = set(changed)
    kept = [e for e in entries if e[0] not in changed_set]
    new_entries = list(kept)

    for rel_path in changed:
        file_path = ROOT / rel_path
        if not file_path.exists():
            print("WARNING: changed file missing in checkout:", rel_path)
            continue
        try:
            old_path = subprocess.run(
                ["git", "show", f"{base}:{rel_path}"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        except subprocess.CalledProcessError:
            old_path = ""
        old_todos = []
        for lineno, line in enumerate(old_path.splitlines(), 1):
            match = TODO_RE.search(line)
            if match:
                description = match.group(1).strip()
                if description.startswith(":"):
                    description = description[1:].strip()
                if description:
                    old_todos.append((lineno, description))
        baseline_for_file = [e for e in entries if e[0] == rel_path]
        current = extract_todos(file_path)
        print(f"{rel_path}: baseline={len(baseline_for_file)}, main={len(old_todos)}, dev={len(current)}")
        for path, lineno, description in current:
            rendered = f"- [ ] **{path}:{lineno}** - {description}"
            new_entries.append((path, lineno, rendered, description))

    new_entries.sort(key=lambda item: (item[0], item[1]))
    new_body = leading + [e[2] for e in new_entries] + trailing + other
    updated = lines[:title_idx + 1] + new_body + lines[next_heading:]
    README.write_text("\n".join(updated) + "\n", encoding="utf-8")
    print("Updated TODO entries:", len(new_entries))

    # Remove the temporary automation files before committing.
    for candidate in [ROOT / ".github" / "update_todos.py", ROOT / ".github" / "workflows" / "update_todos.yml"]:
        if candidate.exists():
            candidate.unlink()


if __name__ == "__main__":
    main()
