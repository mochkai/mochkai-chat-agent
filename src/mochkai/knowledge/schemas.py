"""Front matter schemas for each Knowledge Base content type.

Every retrievable Knowledge Base file is markdown with YAML front matter. The folder a
file lives in decides its content type (``docs/DESIGN.md`` section 6), and the content
type decides which schema its front matter must satisfy. Unknown keys are rejected so a
typo in a field name fails ingest instead of being silently dropped.
"""

from enum import StrEnum
from typing import Annotated, ClassVar

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints

# A non-empty string with surrounding whitespace removed.
NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

# A month written as ``YYYY-MM`` (e.g. ``2021-03``). YAML keeps this as a string.
YearMonth = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]

# Values allowed in VectorStore metadata (a subset S3 Vectors also accepts).
type MetadataValue = str | int | float | bool | list[str]


class ContentType(StrEnum):
    """The kinds of Knowledge Base content that are chunked and embedded."""

    WORK_HISTORY = "work_history"
    PORTFOLIO_PROJECT = "portfolio_project"
    PROJECT_STORY = "project_story"
    PERSONAL_NOTE = "personal_note"


class Link(BaseModel):
    """A labelled link to a resource, such as a repository or a live demo."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    label: NonEmptyStr
    url: HttpUrl


class FrontMatter(BaseModel):
    """Fields shared by every content type.

    Attributes:
        title: Human-readable title of the file, prefixed to every chunk.
        tags: Free-form keywords that help retrieval and filtering.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    content_type: ClassVar[ContentType]

    title: NonEmptyStr
    tags: list[NonEmptyStr] = Field(default_factory=list[str])

    def to_metadata(self) -> dict[str, MetadataValue]:
        """Flatten the front matter into VectorStore metadata.

        Returns:
            A mapping of metadata keys to values. Lists are kept as lists of strings,
            optional fields that are unset are omitted.
        """
        return {"title": self.title, "tags": list(self.tags)}


class WorkHistoryFrontMatter(FrontMatter):
    """Front matter for one role in the Owner's **Work History**.

    Attributes:
        employer: The employer's name.
        role: The Owner's job title.
        start: First month in the role, as ``YYYY-MM``.
        end: Last month in the role, as ``YYYY-MM``; omitted for a current role.
        location: Where the role was based (city, country or "Remote").
        skills: Technologies and skills used in the role.
    """

    content_type: ClassVar[ContentType] = ContentType.WORK_HISTORY

    employer: NonEmptyStr
    role: NonEmptyStr
    start: YearMonth
    end: YearMonth | None = None
    location: NonEmptyStr | None = None
    skills: list[NonEmptyStr] = Field(default_factory=list[str])

    def to_metadata(self) -> dict[str, MetadataValue]:
        """Flatten the front matter into VectorStore metadata.

        Returns:
            The shared fields plus employer, role, dates, location and skills. A current
            role has ``end`` set to ``"present"``.
        """
        metadata = super().to_metadata()
        metadata.update(
            employer=self.employer,
            role=self.role,
            start=self.start,
            end=self.end or "present",
            skills=list(self.skills),
        )
        if self.location is not None:
            metadata["location"] = self.location
        return metadata


class PortfolioProjectFrontMatter(FrontMatter):
    """Front matter for one **Portfolio Project**.

    Attributes:
        summary: One-sentence description of the project.
        tech: Technologies the project is built with.
        year: Year the project was started or released.
        links: Links to the repository, a demo or a write-up.
    """

    content_type: ClassVar[ContentType] = ContentType.PORTFOLIO_PROJECT

    summary: NonEmptyStr
    tech: list[NonEmptyStr] = Field(default_factory=list[str])
    year: int | None = Field(default=None, ge=1990, le=2100)
    links: list[Link] = Field(default_factory=list[Link])

    def to_metadata(self) -> dict[str, MetadataValue]:
        """Flatten the front matter into VectorStore metadata.

        Returns:
            The shared fields plus summary, tech, year and link URLs.
        """
        metadata = super().to_metadata()
        metadata.update(
            summary=self.summary,
            tech=list(self.tech),
            links=[str(link.url) for link in self.links],
        )
        if self.year is not None:
            metadata["year"] = self.year
        return metadata


class ProjectStoryFrontMatter(FrontMatter):
    """Front matter for one **Project Story**.

    Attributes:
        questions: Behavioural interview questions the story answers, for example
            "Tell me about a time you handled a production incident".
        related_to: The employer or Portfolio Project the story comes from.
        skills: Skills the story demonstrates (e.g. "leadership", "incident response").
    """

    content_type: ClassVar[ContentType] = ContentType.PROJECT_STORY

    questions: list[NonEmptyStr] = Field(min_length=1)
    related_to: NonEmptyStr | None = None
    skills: list[NonEmptyStr] = Field(default_factory=list[str])

    def to_metadata(self) -> dict[str, MetadataValue]:
        """Flatten the front matter into VectorStore metadata.

        Returns:
            The shared fields plus questions, related_to and skills.
        """
        metadata = super().to_metadata()
        metadata.update(questions=list(self.questions), skills=list(self.skills))
        if self.related_to is not None:
            metadata["related_to"] = self.related_to
        return metadata


class PersonalNoteFrontMatter(FrontMatter):
    """Front matter for one file of **Personal Notes** (hobbies, gaming, interests).

    Only the shared fields (``title`` and ``tags``) are used.
    """

    content_type: ClassVar[ContentType] = ContentType.PERSONAL_NOTE


# Knowledge Base folder (relative to the Knowledge Base root) -> front matter schema.
CONTENT_FOLDERS: dict[str, type[FrontMatter]] = {
    "work-history": WorkHistoryFrontMatter,
    "projects": PortfolioProjectFrontMatter,
    "stories": ProjectStoryFrontMatter,
    "personal": PersonalNoteFrontMatter,
}
