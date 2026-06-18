from app.services.ai_detection import classify_commit, is_ai_identity, is_bot_identity


def test_human_commit_is_clean():
    is_ai, signals = classify_commit("Alice Doe", "alice@example.com", "fix: handle null user")
    assert not is_ai
    assert signals == []


def test_claude_coauthor_trailer():
    msg = "Add retry logic\n\nCo-Authored-By: Claude <noreply@anthropic.com>"
    is_ai, signals = classify_commit("Alice Doe", "alice@example.com", msg)
    assert is_ai
    assert "ai_coauthor_trailer" in signals


def test_generated_with_marker():
    msg = "feat: dashboard\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)"
    is_ai, signals = classify_commit("Alice", "a@x.com", msg)
    assert is_ai
    assert "ai_generator_marker" in signals


def test_ai_author_identity():
    is_ai, signals = classify_commit("Devin AI", "devin-ai-integration[bot]@users.noreply.github.com", "update")
    assert is_ai
    assert "ai_author_identity" in signals


def test_dependency_bot():
    assert is_bot_identity("dependabot[bot]", "support@github.com")
    is_ai, signals = classify_commit("dependabot[bot]", "x@y.com", "bump lodash")
    assert is_ai  # bots count toward non-human share
    assert "bot_author_identity" in signals


def test_copilot_coauthor():
    msg = "tweak\n\nCo-authored-by: GitHub Copilot <copilot@github.com>"
    is_ai, _ = classify_commit("Bob", "bob@x.com", msg)
    assert is_ai


def test_anthropic_identity():
    assert is_ai_identity("Claude", "noreply@anthropic.com")
    assert not is_ai_identity("Claudia Mendes", "claudia@example.com")
