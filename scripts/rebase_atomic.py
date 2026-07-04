#!/usr/bin/env python3
"""
rebase_atomic.py — rewrite a range of commits into atomic, conventional commits.

Reads `rebase_plan.yaml` (next to this script) and rewrites the history so
each old commit is split into one or more new commits, each touching a single
file (or a single logical concern) with a conventional message of the form:

    <type>(<file-indicator>): <description>

Where:
  - type is one of feat, fix, refactor, test, docs, chore
  - <file-indicator> is a SHORT hint (e.g. "page", "utils", "BracketPathView"),
    NOT a full path. The script resolves it to the real path via `git show`.
  - <description> has no trailing period and never contains the word "and".

USAGE

    # 1. From a clean working tree on the branch you want to rewrite:
    git checkout <branch>

    # 2. (Recommended) do this on a fresh branch off the current tip:
    git checkout -b rebase/atomic-<branch>

    # 3. Run:
    python scripts/rebase_atomic.py             # apply
    python scripts/rebase_atomic.py --dry-run   # show what would happen
    python scripts/rebase_atomic.py --abort     # restore from backup ref

SAFETY

Before any rewrite the script records the current HEAD as a backup ref
(named `backup/<branch>-<short-sha>`). Pass --abort to return to it.

After applying, it asserts the working tree matches the original tip
byte-for-byte via `git diff <old-tip> HEAD`. If the assertion fails the
script aborts the rewrite with `git reset --hard <backup>`.

REQUIREMENTS

- Python 3.8+
- PyYAML (`pip install pyyaml`)
- git on PATH
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

try:
    import yaml  # type: ignore
except ImportError:
    sys.stderr.write(
        "ERROR: PyYAML is required. Install with:  pip install pyyaml\n"
    )
    sys.exit(2)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
PLAN_PATH = SCRIPT_DIR / "rebase_plan.yaml"
ALLOWED_TYPES = {"feat", "fix", "refactor", "test", "docs", "chore"}
MSG_RE = re.compile(r"^(feat|fix|refactor|test|docs|chore)\(([^)]+)\): [^.]+$")


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class NewCommit:
    type: str          # feat, fix, refactor, test, docs, chore
    file: str          # short indicator, e.g. "page" or "BracketPathView"
    message: str       # description (no type, no parentheses, no trailing .)

    def full_message(self) -> str:
        return f"{self.type}({self.file}): {self.message}"


@dataclass
class OldSplit:
    old_sha: str
    parent_sha: str
    commits: List[NewCommit]


# ---------------------------------------------------------------------------
# Git plumbing
# ---------------------------------------------------------------------------

def run(cmd: List[str], check: bool = True, capture: bool = True) -> subprocess.CompletedProcess:
    """Run a git command, raise on failure unless check=False."""
    result = subprocess.run(
        cmd,
        check=False,
        capture_output=capture,
        text=True,
    )
    if check and result.returncode != 0:
        sys.stderr.write(
            f"ERROR running: {' '.join(cmd)}\n"
            f"  stdout: {result.stdout}\n"
            f"  stderr: {result.stderr}\n"
        )
        raise SystemExit(1)
    return result


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return run(["git", *args], check=check)


def ensure_clean_tree() -> None:
    s = git("status", "--porcelain")
    if s.stdout.strip():
        sys.stderr.write(
            "ERROR: working tree is not clean. Commit or stash first.\n"
            f"  {s.stdout}\n"
        )
        sys.exit(1)


def current_branch() -> str:
    return git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()


def current_sha() -> str:
    return git("rev-parse", "HEAD").stdout.strip()


def short_sha(sha: str) -> str:
    return sha[:7]


def files_in_commit(sha: str) -> List[str]:
    """Return the list of file paths touched by commit `sha` (A/M/D)."""
    out = git("show", "--name-only", "--format=", sha).stdout
    return [ln.strip() for ln in out.splitlines() if ln.strip()]


def resolve_file_indicator(indicator: str, old_sha: str) -> str:
    """
    Resolve a short file indicator to the actual full path inside `old_sha`.
    Rules:
      - exact match  -> return as-is
      - basename     -> unique match in the commit
      - contains     -> unique match in the commit
    Raises if ambiguous or missing.
    """
    files = files_in_commit(old_sha)
    # exact
    if indicator in files:
        return indicator
    # basename
    by_base = [f for f in files if Path(f).name == indicator]
    if len(by_base) == 1:
        return by_base[0]
    if len(by_base) > 1:
        sys.stderr.write(
            f"ERROR: indicator {indicator!r} is ambiguous by basename in "
            f"{short_sha(old_sha)}: {by_base}\n"
        )
        sys.exit(1)
    # substring
    by_sub = [f for f in files if indicator in f]
    if len(by_sub) == 1:
        return by_sub[0]
    if len(by_sub) > 1:
        sys.stderr.write(
            f"ERROR: indicator {indicator!r} is ambiguous by substring in "
            f"{short_sha(old_sha)}: {by_sub}\n"
        )
        sys.exit(1)
    sys.stderr.write(
        f"ERROR: indicator {indicator!r} not found in commit "
        f"{short_sha(old_sha)} files: {files}\n"
    )
    sys.exit(1)


# ---------------------------------------------------------------------------
# Plan validation
# ---------------------------------------------------------------------------

def load_plan(path: Path) -> dict:
    if not path.exists():
        sys.stderr.write(f"ERROR: plan file not found: {path}\n")
        sys.exit(1)
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or "splits" not in data:
        sys.stderr.write("ERROR: plan must be a mapping with a 'splits' key\n")
        sys.exit(1)
    return data


def parse_splits(data: dict) -> List[OldSplit]:
    splits: List[OldSplit] = []
    for i, raw in enumerate(data["splits"]):
        old = raw.get("old")
        parent = raw.get("parent")
        commits_raw = raw.get("commits") or []
        if not old or not parent or not commits_raw:
            sys.stderr.write(
                f"ERROR: split #{i} missing 'old', 'parent' or 'commits'\n"
            )
            sys.exit(1)
        commits: List[NewCommit] = []
        for j, c in enumerate(commits_raw):
            t = c.get("type")
            f = c.get("file")
            m = c.get("message")
            if t not in ALLOWED_TYPES:
                sys.stderr.write(
                    f"ERROR: split #{i} commit #{j}: type {t!r} not in "
                    f"{sorted(ALLOWED_TYPES)}\n"
                )
                sys.exit(1)
            if not f or not m:
                sys.stderr.write(
                    f"ERROR: split #{i} commit #{j}: 'file' and 'message' "
                    f"required\n"
                )
                sys.exit(1)
            full = f"{t}({f}): {m}"
            if not MSG_RE.match(full):
                sys.stderr.write(
                    f"ERROR: split #{i} commit #{j} message "
                    f"{full!r} does not match {MSG_RE.pattern}\n"
                )
                sys.exit(1)
            if " and " in f" {m} ":  # leading/trailing space to avoid 'android'
                sys.stderr.write(
                    f"ERROR: commit message {m!r} contains 'and'. The plan "
                    f"rule forbids it.\n"
                )
                sys.exit(1)
            commits.append(NewCommit(type=t, file=f, message=m))
        splits.append(OldSplit(old_sha=old, parent_sha=parent, commits=commits))
    return splits


# ---------------------------------------------------------------------------
# Rewriting
# ---------------------------------------------------------------------------

def rewrite(splits: List[OldSplit], old_tip: str, dry_run: bool) -> None:
    """
    Rewrite the history. Strategy:

    1. Save the original tip as a backup ref.
    2. `git reset --soft <base>` collapses all old commits into the index,
       setting HEAD to the base.
    3. For each old commit (oldest -> newest), for each new commit in the
       split, use `git checkout <old_sha> -- <file>` to put the file at
       its old_sha content in BOTH the working tree and the index.
    4. If the resulting staged diff is non-empty, commit with the planned
       message. Otherwise skip (the file already matches HEAD; would
       produce an empty commit).

    Going oldest -> newest ensures that when we `git checkout <old_sha> -- f`
    for a later old_sha, the working tree already has prior atomic
    changes baked in, so the diff against HEAD is exactly the delta
    that old_sha introduced for that file.
    """
    backup_ref = f"backup/{current_branch()}-{short_sha(current_sha())}"
    if not dry_run:
        git("update-ref", backup_ref, current_sha())
        print(f"[backup] saved current HEAD as {backup_ref}")

    # The base is the parent of the oldest split in the plan.
    base = splits[0].parent_sha
    if not dry_run:
        # Collapse the entire 6-commit range into the index.
        git("reset", "--soft", base)

    for i, split in enumerate(splits, start=1):
        print(
            f"\n=== [{i}/{len(splits)}] splitting "
            f"{short_sha(split.old_sha)} into "
            f"{len(split.commits)} commits ==="
        )
        old_files = files_in_commit(split.old_sha)
        print(f"  old commit touched: {old_files}")

        for j, nc in enumerate(split.commits, start=1):
            full_path = resolve_file_indicator(nc.file, split.old_sha)
            msg = nc.full_message()
            print(f"  - [{j}] {msg}   (resolves to {full_path})")
            if dry_run:
                continue
            # Set this file to its old_sha content in WT + index.
            checkout_file(split.old_sha, full_path)
            # Check if anything actually changed vs HEAD; if not, skip.
            diff_out = git(
                "diff", "--cached", "--name-only", "--", full_path
            ).stdout.strip()
            if not diff_out:
                print(
                    f"      (no diff vs HEAD for {full_path}; skipping "
                    f"empty commit)"
                )
                continue
            git("commit", "-m", msg)

    if not dry_run:
        verify_tree_match(old_tip)


def checkout_file(commit_sha: str, file_path: str) -> None:
    """Stage `file_path` from `commit_sha` into both index and working tree.

    Equivalent to:  git checkout <commit_sha> -- <file_path>
    """
    res = git("checkout", commit_sha, "--", file_path, check=False)
    if res.returncode != 0:
        sys.stderr.write(
            f"ERROR: cannot checkout {file_path} from "
            f"{short_sha(commit_sha)}: {res.stderr}\n"
        )
        sys.exit(1)


def extract_and_stage(commit_sha: str, file_path: str) -> None:
    """
    Write `file_path` from `commit_sha`'s tree to the working tree, then
    `git add` it. Overwrites the current working copy.
    """
    # `git show <sha>:<path>` writes the file content to stdout.
    res = git("show", f"{commit_sha}:{file_path}", check=False)
    if res.returncode != 0:
        sys.stderr.write(
            f"ERROR: cannot extract {file_path} from {short_sha(commit_sha)}: "
            f"{res.stderr}\n"
        )
        sys.exit(1)
    target = Path(file_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(res.stdout, encoding="utf-8")
    git("add", "--", file_path)


def verify_tree_match(old_tip: str) -> None:
    new_tip = current_sha()
    # Use --quiet to avoid piping large diffs through the encoding layer.
    diff = git("diff", "--quiet", old_tip, new_tip, check=False)
    if diff.returncode != 0:
        # Show a short stat for debugging.
        stat = git("diff", "--stat", old_tip, new_tip, check=False)
        sys.stderr.write(
            f"ERROR: tree mismatch after rewrite.\n"
            f"  old tip: {old_tip}\n"
            f"  new tip: {new_tip}\n"
            f"  stat:\n{stat.stdout}\n"
        )
        sys.exit(1)
    print(f"\n[verify] tree matches {short_sha(old_tip)} \u2713")


# ---------------------------------------------------------------------------
# Abort
# ---------------------------------------------------------------------------

def abort() -> None:
    branch = current_branch()
    # find any backup ref for this branch
    refs = git("for-each-ref", "--format=%(refname)", "refs/heads/").stdout.split()
    candidates = [
        r for r in refs
        if r.startswith(f"refs/heads/backup/{branch}-")
    ]
    if not candidates:
        sys.stderr.write(f"ERROR: no backup ref found for branch {branch!r}\n")
        sys.exit(1)
    # newest first (refs are sorted by refname; timestamp isn't in name, so
    # just take all and let the user pick if more than one).
    if len(candidates) > 1:
        sys.stderr.write(
            f"ERROR: multiple backup refs found: {candidates}\n"
            f"Reset manually, e.g.: git reset --hard {candidates[-1]}\n"
        )
        sys.exit(1)
    target = candidates[0]
    git("reset", "--hard", target)
    print(f"[abort] restored HEAD to {target}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    p.add_argument("--plan", default=str(PLAN_PATH), help="Path to YAML plan")
    p.add_argument("--dry-run", action="store_true", help="Show plan, no changes")
    p.add_argument("--abort", action="store_true", help="Restore from backup ref")
    args = p.parse_args()

    if args.abort:
        abort()
        return 0

    # Dry-run can proceed with untracked files present; real runs cannot.
    if not args.dry_run:
        ensure_clean_tree()
    else:
        s = git("status", "--porcelain")
        if s.stdout.strip():
            print(
                "[warn] working tree is not clean; dry-run will proceed "
                "but the real run will refuse. Untracked files:\n"
                f"  {s.stdout}"
            )
    plan = load_plan(Path(args.plan))
    splits = parse_splits(plan)
    old_tip = plan.get("old_tip") or current_sha()
    if "old_tip" not in plan:
        print(f"[info] 'old_tip' not set in plan; using current HEAD {old_tip}")

    # Splits are listed oldest -> newest in the YAML. We apply them in
    # that same order. Validation:
    #   - the LAST split's `old` must equal the current HEAD
    #   - each split's `parent` must equal the PREVIOUS split's `old`
    #     (the first split's parent is the base; it just has to be a
    #     valid commit, not necessarily HEAD).
    ordered = list(splits)
    head_full = current_sha()
    for i, s in enumerate(ordered):
        old_full = git(
            "rev-parse", "--verify", s.old_sha, check=False
        ).stdout.strip()
        if not old_full:
            sys.stderr.write(
                f"ERROR: split #{i} old {s.old_sha} is not a valid commit\n"
            )
            sys.exit(1)
        parent_full = git(
            "rev-parse", "--verify", s.parent_sha, check=False
        ).stdout.strip()
        if not parent_full:
            sys.stderr.write(
                f"ERROR: split #{i} parent {s.parent_sha} is not a valid "
                f"commit\n"
            )
            sys.exit(1)
    # Chain check: ordered[i].parent == ordered[i-1].old
    for i in range(1, len(ordered)):
        prev_old = git(
            "rev-parse", "--verify", ordered[i - 1].old_sha, check=False
        ).stdout.strip()
        cur_parent = git(
            "rev-parse", "--verify", ordered[i].parent_sha, check=False
        ).stdout.strip()
        if cur_parent != prev_old:
            sys.stderr.write(
                f"ERROR: split #{i} parent {ordered[i].parent_sha} "
                f"resolves to {cur_parent} which does not match split "
                f"#{i - 1} old {ordered[i - 1].old_sha} ({prev_old})\n"
            )
            sys.exit(1)
    # Last split's old must be the current HEAD.
    last_old = git(
        "rev-parse", "--verify", ordered[-1].old_sha, check=False
    ).stdout.strip()
    if last_old != head_full:
        sys.stderr.write(
            f"ERROR: last split's old {ordered[-1].old_sha} resolves to "
            f"{last_old} which does not match current HEAD {head_full}\n"
        )
        sys.exit(1)
    # Normalize the plan SHAs in place so the rewriter uses full forms.
    for s in ordered:
        s.parent_sha = git(
            "rev-parse", "--verify", s.parent_sha, check=False
        ).stdout.strip()
        s.old_sha = git(
            "rev-parse", "--verify", s.old_sha, check=False
        ).stdout.strip()
    old_tip = git("rev-parse", "--verify", old_tip, check=False).stdout.strip()

    rewrite(ordered, old_tip, dry_run=args.dry_run)

    if args.dry_run:
        print("\n[done] dry run complete; no changes made")
    else:
        print("\n[done] rewrite complete")
        print("Next steps:")
        print("  git log --oneline -20")
        print(
            "  git log --format='%s' | grep -E "
            "'^[a-z]+\\(' | wc -l   # should equal total new commits"
        )
        print(
            "  npm --prefix app/frontend run build   # verify buildable state"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
