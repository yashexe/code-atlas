from app.ingest.gitlog import RS, US, parse_log_output


def record(sha, name, email, date, body, numstat):
    return f"{RS}{sha}{US}{name}{US}{email}{US}{date}{US}{body}{US}\n{numstat}\n"


def test_parse_two_commits():
    output = record(
        "abc123", "Alice", "alice@x.com", "2026-05-01T10:00:00+00:00",
        "fix: a thing\n\nwith a multi-line body\nand\x09tabs",
        "10\t2\tsrc/a.py\n3\t1\tsrc/b.py",
    ) + record(
        "def456", "Bob", "bob@x.com", "2026-05-02T11:00:00+02:00",
        "feat: b", "-\t-\tassets/logo.png\n5\t0\tREADME.md",
    )
    commits = parse_log_output(output)
    assert len(commits) == 2

    first = commits[0]
    assert first.sha == "abc123"
    assert first.author_email == "alice@x.com"
    assert first.files == [("src/a.py", 10, 2), ("src/b.py", 3, 1)]
    assert "multi-line body" in first.message

    second = commits[1]
    # binary file (-) skipped, text file kept
    assert second.files == [("README.md", 5, 0)]
    assert second.authored_at.utcoffset().total_seconds() == 7200


def test_parse_empty_and_garbage():
    assert parse_log_output("") == []
    assert parse_log_output("not a record at all") == []
