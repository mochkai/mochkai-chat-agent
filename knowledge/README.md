# Knowledge Base

Markdown files (with YAML front matter) that the agent answers from: work history,
projects, stories, personal notes, the Personality Profile, the Off-limits list and
`faq.yaml`. Written by the Owner. See `docs/DESIGN.md` section 5.

Milestone 1 uses the Personality Profile and Work History directly in the prompt;
milestone 2 chunks and embeds everything here into S3 Vectors.

The files shipped here (`personality.md`, `off-limits.md` and
`work-history/example-role.md`) are **templates** for the Owner to replace. HTML
comments (`<!-- ... -->`) are notes for the Owner and never reach the prompt.
