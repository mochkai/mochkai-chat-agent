"""Seam 3: ingest a fixture Knowledge Base and check what ends up in the VectorStore."""

import shutil
from pathlib import Path

import pytest

from mochkai.knowledge import (
    FakeEmbedder,
    InMemoryVectorStore,
    KnowledgeBaseError,
    VectorRecord,
    ingest,
)
from mochkai.knowledge.loader import parse_document
from mochkai.knowledge.schemas import CONTENT_FOLDERS

FIXTURE_KB = Path(__file__).parent / "fixtures" / "kb-ingest"
REPO_KB = Path(__file__).parent.parent / "knowledge"

EXPECTED_IDS = [
    "personal/gaming.md#0",
    "projects/anvil-tracker.md#0",
    "projects/anvil-tracker.md#1",
    "stories/checkout-incident.md#0",
    "stories/checkout-incident.md#1",
    "stories/checkout-incident.md#2",
    "work-history/acme-corp.md#0",
    "work-history/acme-corp.md#1",
    "work-history/acme-corp.md#2",
    "work-history/acme-corp.md#3",
]


@pytest.fixture
def kb(tmp_path: Path) -> Path:
    """A writable copy of the fixture Knowledge Base."""
    return Path(shutil.copytree(FIXTURE_KB, tmp_path / "knowledge"))


@pytest.fixture
def store() -> InMemoryVectorStore:
    return InMemoryVectorStore()


def by_id(store: InMemoryVectorStore) -> dict[str, VectorRecord]:
    return {record.id: record for record in store.records()}


def test_ingest_stores_one_record_per_chunk_with_ids_from_source_and_index(
    kb: Path, store: InMemoryVectorStore
) -> None:
    report = ingest(kb, FakeEmbedder(), store)

    assert [record.id for record in store.records()] == EXPECTED_IDS
    assert report.record_count == len(EXPECTED_IDS)
    assert store.list_sources() == {
        "personal/gaming.md",
        "projects/anvil-tracker.md",
        "stories/checkout-incident.md",
        "work-history/acme-corp.md",
    }


def test_never_embeds_personality_off_limits_faq_templates_or_readme(
    kb: Path, store: InMemoryVectorStore
) -> None:
    ingest(kb, FakeEmbedder(), store)

    stored_text = " ".join(record.text for record in store.records())
    assert "must never be embedded" not in stored_text
    assert "TEMPLATE" not in stored_text
    assert "Fixture Knowledge Base" not in stored_text


def test_work_history_records_carry_front_matter_and_heading_metadata(
    kb: Path, store: InMemoryVectorStore
) -> None:
    ingest(kb, FakeEmbedder(), store)
    records = by_id(store)

    intro = records["work-history/acme-corp.md#0"]
    assert intro.metadata == {
        "source": "work-history/acme-corp.md",
        "content_type": "work_history",
        "title": "Senior Engineer at Acme Corp",
        "tags": ["backend", "serverless"],
        "employer": "Acme Corp",
        "role": "Senior Software Engineer",
        "start": "2021-03",
        "end": "present",
        "location": "Remote",
        "skills": ["Python", "AWS Lambda", "DynamoDB"],
        "heading": "",
        "chunk_index": 0,
    }
    assert intro.text.startswith("Senior Engineer at Acme Corp\n\n")

    nested = records["work-history/acme-corp.md#2"]
    assert nested.metadata["heading"] == "Highlights > Checkout rewrite"
    assert nested.text.startswith("Senior Engineer at Acme Corp — Highlights > Checkout rewrite")
    assert "900 ms to 120 ms" in nested.text


def test_other_content_types_carry_their_front_matter(kb: Path, store: InMemoryVectorStore) -> None:
    ingest(kb, FakeEmbedder(), store)
    records = by_id(store)

    project = records["projects/anvil-tracker.md#1"].metadata
    assert project["content_type"] == "portfolio_project"
    assert project["tech"] == ["Python", "FastAPI", "AWS CDK"]
    assert project["links"] == ["https://github.com/example/anvil-tracker"]
    assert project["year"] == 2024
    # A '#' line inside a code fence does not start a new chunk.
    assert "A heading-like line inside a code fence" in records["projects/anvil-tracker.md#1"].text

    story = records["stories/checkout-incident.md#0"].metadata
    assert story["content_type"] == "project_story"
    assert story["questions"] == [
        "Tell me about a time you handled a production incident.",
        "Tell me about a time you worked under pressure.",
    ]
    assert story["related_to"] == "Acme Corp"
    assert story["heading"] == "Situation"

    note = records["personal/gaming.md#0"].metadata
    assert note["content_type"] == "personal_note"
    assert note["tags"] == ["hobbies", "gaming"]


def test_records_are_embedded_and_queryable(kb: Path, store: InMemoryVectorStore) -> None:
    embedder = FakeEmbedder()
    ingest(kb, embedder, store)

    assert all(len(record.vector) == 1024 for record in store.records())
    results = store.query(embedder.embed("speedruns old platformers co-op strategy games"), k=3)
    assert results[0].metadata["source"] == "personal/gaming.md"
    assert [r.score for r in results] == sorted((r.score for r in results), reverse=True)


def test_reingest_replaces_records_instead_of_duplicating(
    kb: Path, store: InMemoryVectorStore
) -> None:
    ingest(kb, FakeEmbedder(), store)
    first = store.records()

    ingest(kb, FakeEmbedder(), store)

    assert store.records() == first


def test_removed_section_stale_chunks_disappear(kb: Path, store: InMemoryVectorStore) -> None:
    ingest(kb, FakeEmbedder(), store)
    story = kb / "stories" / "checkout-incident.md"
    text = story.read_text()
    story.write_text(text.split("## Action")[0])  # drop the Action and Result sections

    ingest(kb, FakeEmbedder(), store)

    source = story.relative_to(kb).as_posix()
    story_ids = [r.id for r in store.records() if r.metadata["source"] == source]
    assert story_ids == ["stories/checkout-incident.md#0"]
    assert not any("dead-letter queue" in r.text for r in store.records())


def test_edited_section_replaces_its_old_text(kb: Path, store: InMemoryVectorStore) -> None:
    ingest(kb, FakeEmbedder(), store)
    note = kb / "personal" / "gaming.md"
    edited = note.read_text().replace("speedruns old platformers", "builds mechanical keyboards")
    note.write_text(edited)

    ingest(kb, FakeEmbedder(), store)

    texts = [r.text for r in store.records()]
    assert any("builds mechanical keyboards" in t for t in texts)
    assert not any("speedruns" in t for t in texts)


def test_deleted_file_records_disappear(kb: Path, store: InMemoryVectorStore) -> None:
    ingest(kb, FakeEmbedder(), store)
    (kb / "projects" / "anvil-tracker.md").unlink()

    report = ingest(kb, FakeEmbedder(), store)

    assert "projects/anvil-tracker.md" not in store.list_sources()
    assert report.removed_sources == ["projects/anvil-tracker.md"]


def test_long_section_is_split_within_the_token_budget(
    kb: Path, store: InMemoryVectorStore
) -> None:
    paragraphs = "\n\n".join(f"Paragraph {i} " + "word " * 60 for i in range(20))
    (kb / "personal" / "long.md").write_text(f"---\ntitle: Long\n---\n\n## Big\n\n{paragraphs}\n")

    report = ingest(kb, FakeEmbedder(), store, max_tokens=200)

    long = next(s for s in report.sources if s.source == "personal/long.md")
    assert len(long.chunks) > 1
    assert all(chunk.tokens <= 200 for chunk in long.chunks)
    assert all(chunk.heading == "Big" for chunk in long.chunks)
    joined = " ".join(r.text for r in store.records() if r.metadata["source"] == "personal/long.md")
    assert all(f"Paragraph {i} " in joined for i in range(20))


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("No front matter at all.\n", "missing front matter"),
        ("---\ntitle: Unclosed\n\nBody\n", "not closed"),
        ("---\ntitle: [unbalanced\n---\n\nBody\n", "not valid YAML"),
        ("---\n- a list\n---\n\nBody\n", "must be a YAML mapping"),
        ("---\ntitle: Gaming\n---\n\n   \n", "no content"),
        ("---\ntitle: Gaming\nmood: happy\n---\n\nBody\n", "mood"),
        ("---\ntags: [x]\n---\n\nBody\n", "title"),
    ],
)
def test_malformed_front_matter_fails_naming_the_file(
    kb: Path, store: InMemoryVectorStore, content: str, expected: str
) -> None:
    (kb / "personal" / "broken.md").write_text(content)

    with pytest.raises(KnowledgeBaseError) as excinfo:
        ingest(kb, FakeEmbedder(), store)

    message = str(excinfo.value)
    assert "personal/broken.md" in message
    assert expected in message


def test_invalid_work_history_fields_are_reported(kb: Path, store: InMemoryVectorStore) -> None:
    (kb / "work-history" / "bad.md").write_text(
        "---\ntitle: Bad\nemployer: Acme\nrole: Dev\nstart: March 2021\n---\n\nBody\n"
    )

    with pytest.raises(KnowledgeBaseError) as excinfo:
        ingest(kb, FakeEmbedder(), store)

    assert "work-history/bad.md" in str(excinfo.value)
    assert "start" in str(excinfo.value)


def test_failed_ingest_leaves_the_store_unchanged(kb: Path, store: InMemoryVectorStore) -> None:
    ingest(kb, FakeEmbedder(), store)
    before = store.records()
    (kb / "projects" / "anvil-tracker.md").unlink()
    (kb / "stories" / "no-questions.md").write_text("---\ntitle: Story\n---\n\nBody\n")

    with pytest.raises(KnowledgeBaseError, match=r"stories/no-questions\.md"):
        ingest(kb, FakeEmbedder(), store)

    assert store.records() == before


def test_every_problem_is_reported_at_once(kb: Path, store: InMemoryVectorStore) -> None:
    (kb / "personal" / "a.md").write_text("no front matter\n")
    (kb / "projects" / "b.md").write_text("---\ntitle: B\n---\n\nBody\n")

    with pytest.raises(KnowledgeBaseError) as excinfo:
        ingest(kb, FakeEmbedder(), store)

    assert len(excinfo.value.problems) == 2


def test_missing_knowledge_base_folder_fails(tmp_path: Path, store: InMemoryVectorStore) -> None:
    with pytest.raises(KnowledgeBaseError, match="does not exist"):
        ingest(tmp_path / "nope", FakeEmbedder(), store)


@pytest.mark.parametrize("folder", ["work-history", "projects", "stories", "personal"])
def test_shipped_templates_satisfy_their_schema(folder: str) -> None:
    template = REPO_KB / folder / "_template.md"

    document = parse_document(template.name, template.read_text(), CONTENT_FOLDERS[folder])

    assert document.front_matter.title


@pytest.mark.parametrize(
    ("name", "ingested"),
    [
        ("templates-engine.md", True),
        ("my-template-notes.md", True),
        ("template.md", False),
        ("Template.md", False),
        ("_draft.md", False),
    ],
)
def test_only_underscore_files_and_template_md_are_skipped(
    kb: Path, store: InMemoryVectorStore, name: str, ingested: bool
) -> None:
    (kb / "personal" / name).write_text("---\ntitle: Engines\n---\n\nBuilds template engines.\n")

    ingest(kb, FakeEmbedder(), store)

    assert (f"personal/{name}" in store.list_sources()) is ingested


def test_mixed_fence_markers_do_not_close_a_code_block(
    kb: Path, store: InMemoryVectorStore
) -> None:
    body = (
        "## Snippets\n\n"
        "```text\n~~~\n# not a heading (inside backticks)\n```\n\n"
        "~~~~\n```\n# not a heading (inside tildes)\n~~~~\n\n"
        "## After\n\nReal section.\n"
    )
    (kb / "personal" / "fences.md").write_text(f"---\ntitle: Fences\n---\n\n{body}")

    ingest(kb, FakeEmbedder(), store)

    headings = [
        r.metadata["heading"]
        for r in store.records()
        if r.metadata["source"] == "personal/fences.md"
    ]
    assert headings == ["Snippets", "After"]
