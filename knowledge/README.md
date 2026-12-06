# Knowledge Base

Markdown files (with YAML front matter) that the agent answers from: work history,
projects, stories, personal notes, the Personality Profile, the Off-limits list and
`faq.yaml`. Written by the Owner. See `docs/DESIGN.md` section 5.

Milestone 1 uses the Personality Profile and Work History directly in the prompt;
milestone 2 chunks and embeds everything here into S3 Vectors.

`personality.md` and `off-limits.md` are shipped as **templates** for the Owner to
replace. Each content folder has a `_template.md` to copy; files whose name starts with
`_` (or is exactly `template.md`) are never ingested and never put in the prompt. HTML
comments (`<!-- ... -->`) are notes for the Owner and never reach the prompt.

`faq.yaml` holds the FAQ Rules the Fallback Responder answers from without calling the
LLM. It ships with placeholder answers; the comments at the top of the file explain the
format and how matching works.
