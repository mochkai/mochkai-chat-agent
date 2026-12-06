"""The system prompt carries Knowledge Base content loaded from files."""

from pathlib import Path

import pytest

from mochkai.graph import build_system_prompt, load_prompt_knowledge, strip_front_matter

FIXTURE_KB = Path(__file__).parent / "fixtures" / "knowledge"
REPO_KB = Path(__file__).parent.parent / "knowledge"


def fixture_prompt(contact_url: str | None = None) -> str:
    knowledge = load_prompt_knowledge(FIXTURE_KB)
    return build_system_prompt(knowledge, owner_name="Alex", contact_url=contact_url)


def test_prompt_includes_personality_profile() -> None:
    assert "board-game metaphors" in fixture_prompt()


def test_prompt_includes_every_off_limits_item() -> None:
    prompt = fixture_prompt()
    assert "Salary expectations" in prompt
    assert "Home address" in prompt


def test_prompt_includes_all_work_history_files() -> None:
    prompt = fixture_prompt()
    assert "Migrated the launch scheduler to AWS Lambda." in prompt
    assert "Led a team of five building the widget API." in prompt


def test_front_matter_is_not_in_the_prompt() -> None:
    prompt = fixture_prompt()
    assert "Personality Profile (test fixture)" not in prompt
    assert "employer: Acme Rockets" not in prompt


def test_prompt_names_the_owner_and_contact_page() -> None:
    prompt = fixture_prompt(contact_url="https://example.com/contact")
    assert "Alex" in prompt
    assert "https://example.com/contact" in prompt


def test_missing_personality_profile_fails_clearly(tmp_path: Path) -> None:
    (tmp_path / "off-limits.md").write_text("- Salary\n")
    with pytest.raises(FileNotFoundError, match=r"personality\.md"):
        load_prompt_knowledge(tmp_path)


def test_missing_work_history_folder_is_allowed(tmp_path: Path) -> None:
    (tmp_path / "personality.md").write_text("Calm.\n")
    (tmp_path / "off-limits.md").write_text("- Salary\n")
    assert load_prompt_knowledge(tmp_path).work_history == ()


def test_shipped_templates_load() -> None:
    knowledge = load_prompt_knowledge(REPO_KB)
    assert knowledge.personality_profile
    assert knowledge.off_limits
    assert knowledge.work_history == ()  # work-history/_template.md is skipped
    assert "TEMPLATE" not in knowledge.personality_profile  # authoring notes are stripped


def test_work_history_templates_and_readme_are_not_in_the_prompt(tmp_path: Path) -> None:
    (tmp_path / "personality.md").write_text("Calm.\n")
    (tmp_path / "off-limits.md").write_text("- Salary\n")
    history = tmp_path / "work-history"
    history.mkdir()
    (history / "2020-01-real.md").write_text("Real role.\n")
    (history / "_template.md").write_text("Template role.\n")
    (history / "template.md").write_text("Another template.\n")
    (history / "README.md").write_text("Notes.\n")

    assert load_prompt_knowledge(tmp_path).work_history == ("Real role.",)


@pytest.mark.parametrize(
    ("raw", "body"),
    [
        ("---\ntitle: x\n---\nBody\n", "Body"),
        ("No front matter\n", "No front matter"),
        ("Text\n---\nnot: front matter\n---\n", "Text\n---\nnot: front matter\n---"),
    ],
)
def test_strip_front_matter(raw: str, body: str) -> None:
    assert strip_front_matter(raw) == body
