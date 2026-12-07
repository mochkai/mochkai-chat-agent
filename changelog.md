# Changelog

All notable changes to this project are documented here. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- Project definition: `README.md`, `docs/DESIGN.md`, `GLOSSARY.md`.
- ADR-0001 (serverless-only stack under a $20/month cap) and ADR-0002 (AWS CDK in Python).
- Architecture, LangGraph flow, ingest pipeline and request-lifecycle sequence diagrams (Lucidchart, with PNG exports in `docs/diagrams/`).
- Python 3.13 tooling skeleton: uv project (`pyproject.toml`, `uv.lock`), ruff, pyright (strict), pytest, the `src/mochkai/` package layout with empty subpackages, placeholder `knowledge/`, `evals/`, `scripts/` and `infra/` folders, and a GitHub Actions CI workflow.
- `AGENTS.md` (with `CLAUDE.md` importing it) and `docs/agents/` config for Matt Pocock's engineering skills (GitHub Issues tracker, default triage labels, single-context domain docs).
- Local command-line chat (milestone 1, #4): `uv run mochkai-chat` talks to Claude on Amazon Bedrock (`us-west-2`), Haiku by default and Sonnet with `--model sonnet` or `MOCHKAI_MODEL=sonnet`. `/new` starts a new conversation; follow-ups see earlier turns of the same conversation (in-memory checkpointer, one thread per conversation id).
- Graph factory `mochkai.graph.build_graph`, which takes the chat model, system prompt and checkpointer as arguments, plus seam-1 tests with a scripted fake chat model.
- System prompt built from Knowledge Base files: the Personality Profile, scope rules (third person, "I don't know", Contact Redirect, declining Off-topic Questions), the off-limits list and the Work History.
- Template Knowledge Base files for the Owner to fill in: `knowledge/personality.md`, `knowledge/off-limits.md` and `knowledge/work-history/_template.md`.
- Pydantic settings (`MOCHKAI_*` environment variables) and `.env.example`; LangSmith tracing is switched on by the `LANGSMITH_*` environment variables only.
- Dependencies: `langgraph`, `langchain-aws`, `langchain-core`, `pydantic-settings`; dev: `botocore-stubs`.
- Knowledge Base ingest (`src/mochkai/knowledge/`): per-content-type front matter schemas (Work History, Portfolio Projects, Project Stories, Personal Notes) with validation errors that name the file; heading-based chunking at about 500 tokens; the `VectorStore` interface with an in-memory implementation; the Embedder interface with Titan Text Embeddings v2 (1024 dimensions, normalized) and a deterministic offline fake; and `ingest()`, which replaces each source's records and removes records of deleted sources. The Personality Profile, off-limits list and FAQ rules are never embedded.
- `mochkai-ingest` console script and `scripts/ingest.py` to run ingest locally against the in-memory store with `--embedder fake|titan`.
- Templates for Portfolio Projects, Project Stories and Personal Notes (`knowledge/*/_template.md`), and a fixture Knowledge Base for ingest tests (`tests/fixtures/kb-ingest/`).
- Template files (name starting with `_`, or exactly `template.md`) and `README.md` are skipped by both ingest and the system prompt's Work History loader (one shared rule). The Work History template was renamed from `example-role.md` to `_template.md` and its front matter now validates against the Work History schema.
- ADR-0003: chunk the Knowledge Base by heading, about 500 tokens, with an estimated token count.
- Dependencies: `pydantic`, `pyyaml`, `boto3`; dev: `types-pyyaml`, `boto3-stubs[bedrock-runtime]`.
- Router and Fallback Responder (milestone 3, #8): the graph now starts at a deterministic `router` node that sends a turn to `fallback_responder` (no LLM call) when the kill switch is on or a short question matches an FAQ Rule, and to `assistant` otherwise. With the kill switch on and no matching rule, the Fallback Responder gives a generic answer linking the portfolio and the contact page. Fallback replies carry their links in the text and in `response_metadata`.
- FAQ Rules file format (`knowledge/faq.yaml`, version 1), validated on load with errors that name the rule; whole-word phrase matching on normalized text, limited to messages of at most `MOCHKAI_FAQ_MAX_WORDS` words (default 12). Placeholder rules ship in `knowledge/faq.yaml` for the Owner to edit, and test fixtures in `tests/fixtures/faq/`.
- `KillSwitch` protocol with an in-memory `StaticKillSwitch`; `build_graph` takes `faq_rules`, `kill_switch`, `faq_max_words`, `portfolio_url` and `contact_url` keyword arguments with defaults.
- `mochkai-chat` loads `faq.yaml` from the Knowledge Base folder (missing file: no rules; malformed: exits with an error), adds `--kill-switch`, and prints Fallback Responder replies with their links as `assistant (fallback)>`.
- Settings `MOCHKAI_PORTFOLIO_URL` and `MOCHKAI_FAQ_MAX_WORDS`.
- `docs/aws-agent-access.md`: the `claude-agent-mochkai` AWS profile for coding agents (managed in the private `mochkai/aws-platform` repo) and the rules the CDK app must follow under the scoped deploy permissions (bootstrap qualifier `mochkai`, `Mochkai*` stack names, `mochkai-` resource names, permissions boundary, no API Gateway CloudWatch role).

### Changed

- DESIGN.md section 12: the FAQ rule format and matching question is decided (section 5, "FAQ rules"); `GLOSSARY.md` adds **FAQ Rule**.
- Claude Code and sub-agents now implement all milestones (DESIGN.md "Who writes what").
- DESIGN.md section 1 now lists speed of delivery and the portfolio piece as the first goal, with learning deferred; the README matches.

- API Gateway (REST API) now fronts the Chat API Lambda, replacing the Lambda Function URL, for throttling and request controls.
- The design doc moved to `docs/DESIGN.md` and now also holds the UI design system.
