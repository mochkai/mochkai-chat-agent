# Mochkai Chat Agent

A chat assistant for my portfolio that answers questions about my career, projects and personality. It is built from scratch with **Python** and **LangGraph** and deployed serverless on **AWS** with **CDK**.

> 🚧 **Status: design phase.** Nothing is implemented yet. See the [design](docs/DESIGN.md) and the [milestones](docs/DESIGN.md#10-milestones).

## Why this exists

1. **To learn.** I'm an experienced TypeScript engineer, and this project is how I get hands-on with Python, LangGraph agents and AWS CDK, built with Claude Code as a coding partner.
2. **To show.** Recruiters and hiring managers visiting my portfolio can ask about my work and get grounded answers. They can also watch how the agent decides what to do.

## What it does

- Answers questions about my **work history**, **portfolio projects** and **project stories** ("tell me about a time…"), using RAG over a hand-curated knowledge base.
- Speaks *about* me in third person, with a tone shaped by a personality profile. It never impersonates me.
- Says "I don't know" instead of making things up.
- Redirects technical requests and off-limits topics to my contact page, and declines off-topic questions.
- Answers frequent questions with a cheap, LLM-free **Fallback Responder**, which is also what keeps it running when the budget kill switch trips.

## Architecture

![Architecture](docs/diagrams/architecture.png)

| Layer | Tech |
|---|---|
| Agent | LangGraph, Claude Haiku on Amazon Bedrock |
| Retrieval | Titan Text Embeddings v2, Amazon S3 Vectors |
| API | API Gateway (REST, streaming) in front of FastAPI on AWS Lambda |
| State | DynamoDB (LangGraph checkpointer, rate limits) |
| Infrastructure | AWS CDK (Python), `us-west-2` |
| Protection | Cloudflare Turnstile, per-IP rate limits, AWS Budgets kill switch |
| Observability | LangSmith |
| Frontend | Next.js chat UI in my portfolio (separate repo) |

The whole stack scales to zero and is designed to stay **under $20/month** ([ADR-0001](docs/adr/0001-serverless-under-20-dollar-cap.md)).

## Documentation

- [Design](docs/DESIGN.md): behaviour, graph, architecture, knowledge base, UI design system and milestones
- [Glossary](GLOSSARY.md): the project's domain language
- [Architecture decisions](docs/adr/)
- Diagrams in Lucidchart: [architecture, LangGraph flow and ingest](https://lucid.app/lucidchart/8af943f8-dc8c-432d-912c-c7582b78e759/edit) · [request lifecycle](https://lucid.app/lucidchart/9409fc34-21f8-4c2b-a11a-12941a88eec2/edit)
- [Changelog](changelog.md)

## Getting started

Requires [uv](https://docs.astral.sh/uv/). It installs Python 3.13 itself.

```bash
uv sync                                  # install Python 3.13 and all dependencies
uv run ruff check && uv run ruff format  # lint and format
uv run pyright                           # type check (strict)
uv run pytest                            # run the tests
```

The chat itself arrives with milestone 1.
