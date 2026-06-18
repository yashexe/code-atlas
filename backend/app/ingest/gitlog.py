"""Parse `git log --numstat` into structured commits — no git library needed.

Records are delimited with ASCII RS/US control characters so commit bodies
(which contain newlines and arbitrary text) parse unambiguously. Renames are
disabled: a renamed file's history intentionally splits at the rename, which
keeps parsing exact; rename-following is a roadmap item.
"""
import subprocess
from dataclasses import dataclass, field
from datetime import datetime

RS = "\x1e"  # record separator: one commit
US = "\x1f"  # unit separator: fields within a commit

LOG_FORMAT = f"{RS}%H{US}%an{US}%ae{US}%aI{US}%B{US}"


@dataclass
class ParsedCommit:
    sha: str
    author_name: str
    author_email: str
    authored_at: datetime
    message: str
    files: list = field(default_factory=list)  # [(path, additions, deletions)]


def git(repo_dir: str, *args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", "-C", repo_dir, *args],
        capture_output=True,
        text=True,
        errors="replace",
    )
    if check and result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])} failed: {result.stderr.strip()[:500]}")
    return result.stdout


def parse_log_output(output: str) -> list[ParsedCommit]:
    commits: list[ParsedCommit] = []
    for record in output.split(RS):
        if not record.strip():
            continue
        parts = record.split(US)
        if len(parts) < 6:
            continue
        sha, name, email, date_iso, body, numstat_block = parts[:6]
        try:
            authored_at = datetime.fromisoformat(date_iso.strip())
        except ValueError:
            continue
        commit = ParsedCommit(
            sha=sha.strip(),
            author_name=name.strip(),
            author_email=email.strip(),
            authored_at=authored_at,
            message=body.strip()[:4000],
        )
        for line in numstat_block.strip().splitlines():
            cols = line.split("\t")
            if len(cols) != 3:
                continue
            adds, dels, path = cols
            if not path or adds == "-" or dels == "-":  # binary files
                continue
            try:
                commit.files.append((path.strip(), int(adds), int(dels)))
            except ValueError:
                continue
        commits.append(commit)
    return commits


def read_history(repo_dir: str, max_commits: int = 5000) -> list[ParsedCommit]:
    output = git(
        repo_dir,
        "log",
        f"-{max_commits}",
        "--no-merges",
        "--no-renames",
        "--numstat",
        f"--pretty=format:{LOG_FORMAT}",
    )
    return parse_log_output(output)


def head_sha(repo_dir: str) -> str:
    return git(repo_dir, "rev-parse", "HEAD").strip()


def current_branch(repo_dir: str) -> str:
    return git(repo_dir, "rev-parse", "--abbrev-ref", "HEAD").strip()
