# Changelog

All notable changes to this project are documented here. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- Project definition: `README.md`, `docs/DESIGN.md`, `GLOSSARY.md`.
- ADR-0001 (serverless-only stack under a $20/month cap) and ADR-0002 (AWS CDK in Python).
- Architecture, LangGraph flow, ingest pipeline and request-lifecycle sequence diagrams (Lucidchart, with PNG exports in `docs/diagrams/`).
- Python 3.13 tooling skeleton: uv project (`pyproject.toml`, `uv.lock`), ruff, pyright (strict), pytest, the `src/mochkai/` package layout with empty subpackages, placeholder `knowledge/`, `evals/`, `scripts/` and `infra/` folders, and a GitHub Actions CI workflow.
- `AGENTS.md` (with `CLAUDE.md` importing it) and `docs/agents/` config for Matt Pocock's engineering skills (GitHub Issues tracker, default triage labels, single-context domain docs).

### Changed

- Claude Code and sub-agents now implement all milestones (DESIGN.md "Who writes what").

- API Gateway (REST API) now fronts the Chat API Lambda, replacing the Lambda Function URL, for throttling and request controls.
- The design doc moved to `docs/DESIGN.md` and now also holds the UI design system.
