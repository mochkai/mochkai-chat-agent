# Mochkai Chat Agent

A chat assistant for my portfolio that answers questions about my career, projects and personality. It is built from scratch with **Python** and **LangGraph** and deployed serverless on **AWS** with **CDK**.

> 🚧 **Status: milestone 1 (local command-line chat).** See the [design](docs/DESIGN.md) and the [milestones](docs/DESIGN.md#10-milestones).

## Why this exists

1. **To show.** Recruiters and hiring managers visiting my portfolio can ask about my work and get grounded answers. They can also watch how the agent decides what to do.
2. **To learn (later).** I'm an experienced TypeScript engineer. Claude Code builds this project fast; getting hands-on with the Python, LangGraph and AWS CDK internals comes in a later pass.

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

### Local chat (milestone 1)

The local chat talks to real Amazon Bedrock in `us-west-2`, so it needs AWS credentials that boto3 can find (for example `AWS_PROFILE=...` or `aws sso login`) and access to the Claude models in that account.

```bash
uv run mochkai-chat                      # Claude Haiku (default)
uv run mochkai-chat --model sonnet       # Claude Sonnet
uv run mochkai-chat --conversation-id demo-1
uv run mochkai-chat --kill-switch        # only the Fallback Responder answers (no LLM)
```

Inside the chat, `/new` starts a new conversation and `/quit` (or Ctrl-D) leaves. Follow-up questions see the earlier turns of the same conversation; memory is in-process only for now.

The system prompt is built from the Knowledge Base: `knowledge/personality.md`, `knowledge/off-limits.md` and every file in `knowledge/work-history/`. The shipped files are templates for the Owner to replace.

Short questions that match an FAQ Rule in `knowledge/faq.yaml` are answered by the Fallback Responder without calling the LLM, and printed as `assistant (fallback)>` with their links. See `docs/DESIGN.md` section 5, "FAQ rules".

**Settings** (environment variables, see `src/mochkai/settings.py` and [`.env.example`](.env.example)):

| Variable | Default | Purpose |
|---|---|---|
| `MOCHKAI_MODEL` | `haiku` | `haiku` or `sonnet` (the `--model` flag overrides it) |
| `MOCHKAI_HAIKU_MODEL_ID` | `us.anthropic.claude-haiku-5-5` | Bedrock inference profile for Haiku |
| `MOCHKAI_SONNET_MODEL_ID` | `us.anthropic.claude-sonnet-5-5` | Bedrock inference profile for Sonnet |
| `MOCHKAI_AWS_REGION` | `us-west-2` | Bedrock Region |
| `MOCHKAI_MAX_TOKENS` | `1024` | Max tokens per reply |
| `MOCHKAI_TEMPERATURE` | model default | Sampling temperature (0 to 1) |
| `MOCHKAI_KNOWLEDGE_DIR` | `knowledge` | Knowledge Base folder |
| `MOCHKAI_OWNER_NAME` | `Thiago` | How the Assistant names the Owner |
| `MOCHKAI_CONTACT_URL` | unset | Contact page used in Contact Redirects (the Fallback Responder links `https://example.com/contact` while unset) |
| `MOCHKAI_PORTFOLIO_URL` | `https://example.com` | Portfolio link in the Fallback Responder's kill-switch answer |
| `MOCHKAI_FAQ_MAX_WORDS` | `12` | Longest question, in words, checked against FAQ Rules |

**LangSmith tracing** is controlled by LangSmith's own environment variables only; nothing in the code turns it on:

| Variable | Purpose |
|---|---|
| `LANGSMITH_TRACING=true` | Turns tracing on |
| `LANGSMITH_API_KEY` | Your LangSmith API key |
| `LANGSMITH_PROJECT` | Project name for the traces (optional, defaults to `default`) |
| `LANGSMITH_ENDPOINT` | Only for a non-default LangSmith region (optional) |

The chat prints whether tracing is on when it starts. Nothing reads `.env` automatically; load it into your shell first, for example `set -a; source .env; set +a`.
