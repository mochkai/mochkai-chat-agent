# Mochkai Chat Agent — Design

This is the project's single design document: the system design and the UI design system both live here.

> Status: **agreed design, pre-implementation** (2026-12-06).
> Vocabulary follows [GLOSSARY.md](../GLOSSARY.md). Key trade-offs are recorded in [docs/adr/](adr/).
> Diagrams (Lucidchart is the source of truth; PNG exports are in [docs/diagrams/](diagrams/)):
> - [Architecture, LangGraph flow and ingest pipeline](https://lucid.app/lucidchart/8af943f8-dc8c-432d-912c-c7582b78e759/edit)
> - [Request lifecycle (sequence diagram)](https://lucid.app/lucidchart/9409fc34-21f8-4c2b-a11a-12941a88eec2/edit)

## 1. Purpose

A chat **Assistant** embedded in the **Owner**'s portfolio that answers **Visitors**' questions about the Owner's career, projects and personality.

The project has two goals, in this order:

1. **Speed of delivery and a portfolio piece.** Ship a working, public, well-documented demo quickly, including a visible view of how the agent "thinks". Claude Code and its sub-agents implement it; the Owner reviews (see section 10, "Who writes what").
2. **Learning (deferred).** Understanding every moving part of the Python, LangGraph and AWS CDK stack comes in a later pass, once the Assistant is live.

### Non-goals

- A general-purpose chatbot. The Assistant only talks about the Owner.
- Impersonating the Owner. The Assistant always speaks about the Owner in third person.
- Long-term memory of Visitors, or lead capture (possible later milestone).
- Multi-cloud portability.

## 2. Behaviour

| Visitor asks… | Assistant does… |
|---|---|
| An **On-topic Question** covered by the **Knowledge Base** | Answers, grounded in retrieved Knowledge Base content |
| An On-topic Question *not* covered | Says it doesn't know; never invents facts about the Owner |
| A technical request (code help, architecture, consulting) | **Contact Redirect**: invites the Visitor to contact the Owner to hire them |
| Anything touching an **Off-limits Topic** (personal identifying details, connections, salary expectations) | **Contact Redirect** |
| An **Off-topic Question** | Politely declines |
| A frequent, simple question (e.g. "what's your stack?") | Answered by the **Fallback Responder**, no LLM call |

Tone comes from the **Personality Profile**, which is always in the prompt. Contact Redirects point to the portfolio's contact page (which links Calendly).

## 3. LangGraph flow

![LangGraph flow](diagrams/langgraph-flow.png)

| Node | Role |
|---|---|
| `router` | Cheap, deterministic routing (no LLM). Sends a question to the Fallback Responder when the kill switch is on **or** a short question matches an **FAQ Rule** (see section 5, "FAQ rules"). Otherwise sends it to `assistant`. |
| `fallback_responder` | Answers from the matching FAQ Rule, with its links. No LLM. Also the only path while the kill switch is on: with no matching rule it gives a generic answer saying the Assistant is temporarily limited, linking the portfolio and the contact page. |
| `assistant` | Claude Haiku on Bedrock with the Personality Profile and scope rules in the system prompt. Decides whether to call tools. Handles answers, Contact Redirects and declines. |
| `search_knowledge` (tool) | Embeds the query with Titan v2 and searches the S3 Vectors index; returns Knowledge Base chunks with their source files. |

**State:** the message history plus retrieved sources (used by the live "how I answered" panel). Fallback Responder replies are ordinary AI messages in that history: the text ends with a markdown list of the links, and `response_metadata` holds `{"route": "fallback", "rule": <rule id or null>, "links": [{"label", "url"}]}` so the command-line chat and the API can render the links. The kill-switch reader is a `KillSwitch` passed to the graph factory (`StaticKillSwitch` locally and in tests; the DynamoDB reader comes in M5), read once per turn. **Persistence:** a LangGraph checkpointer backed by DynamoDB, one thread per conversation, expiring after about a day.

### When does the question become a vector?

Only inside `search_knowledge`, and only when the `assistant` decides to search. The LLM writes the search query as the tool's argument (often a rephrasing of the Visitor's question). The tool embeds that text with Titan v2, then asks S3 Vectors for the nearest Knowledge Base chunks. The Knowledge Base itself was embedded earlier, offline, by the ingest pipeline using the same model, so both sets of vectors are comparable. Questions answered by the Fallback Responder are never embedded.

### Request lifecycle

![Request lifecycle](diagrams/request-sequence.png)

## 4. Architecture

![Architecture](diagrams/architecture.png)

All AWS resources live in `us-west-2` and scale to zero (see [ADR-0001](adr/0001-serverless-under-20-dollar-cap.md)).

| Component | Choice | Notes |
|---|---|---|
| API front door | API Gateway REST API | Response streaming to the browser, stage throttling, CORS allowlist, request size limits. A REST API rather than an HTTP API, because HTTP APIs don't support response streaming (confirm at M5) |
| Chat API | Lambda (container image), FastAPI | Verifies Turnstile, enforces per-IP rate limits, runs the graph and streams SSE |
| LLM | Bedrock — Claude Haiku | Config flag to try Sonnet in development |
| Embeddings | Bedrock — Titan Text Embeddings v2 | Used at ingest time and per query |
| Vector store | S3 Vectors | Behind a small `VectorStore` interface so pgvector could replace it |
| Conversation state | DynamoDB (on-demand, TTL) | LangGraph checkpoints, per-IP rate-limit counters, kill-switch flag |
| Bot protection | Cloudflare Turnstile | UI gets a token; API verifies once per conversation |
| Cost guard | AWS Budgets → SNS → kill-switch Lambda | Alerts at $10 and $18; the kill switch leaves only the Fallback Responder answering |
| Observability | LangSmith (free tier) | Traces every graph run. Knowledge Base text is sent to LangSmith, which is acceptable because it is public anyway |
| Infrastructure as code | AWS CDK in Python | See [ADR-0002](adr/0002-cdk-in-python.md) |
| Frontend | Chat UI in the separate Next.js portfolio repo | Hosted on Vercel or Netlify (decided in that repo); this API only needs a CORS allowlist |

### Cost guardrails

- API Gateway throttling (burst and rate limits per stage) as the first line of defense.
- Per-IP rate limit (DynamoDB counter) and Turnstile verification.
- Caps on message length and turns per conversation.
- Cheapest capable model by default; Fallback Responder answers frequent questions for free.
- Budget alerts plus the automatic kill switch. **Hard ceiling: $20/month.**

## 5. Knowledge Base

Hand-curated markdown in this **public** repo is the source of truth, so it must never contain anything on the Off-limits list.

| Content | Source | How it's used |
|---|---|---|
| **Work History** | One-time LinkedIn export, rewritten by hand | Retrieved (RAG) |
| **Portfolio Projects** | GitHub READMEs, curated by hand | Retrieved (RAG) |
| **Project Stories** | Written by the Owner ("tell me about a time…") | Retrieved (RAG) |
| **Personal Notes** | Written by the Owner (hobbies, gaming, interests) | Retrieved (RAG) |
| **Personality Profile** | Written by the Owner, under ~500 words | Always in the system prompt |
| Off-limits list | Written by the Owner | Prompt rules plus one eval case per item |
| FAQ rules | Written by the Owner | Drive the router and Fallback Responder |

Each file carries YAML front matter (e.g. role, dates, skills, links). An **ingest script** (run locally and in GitHub Actions) chunks the files, embeds them with Titan v2 and upserts them into S3 Vectors.

### Front matter

The folder decides the content type, and each content type has its own front matter schema (Pydantic models in `src/mochkai/knowledge/schemas.py`). Unknown fields are rejected, and missing or invalid front matter fails ingest with a message naming the file. Every type has `title` (required) and `tags` (optional list).

| Folder | Content type | Fields beyond `title` and `tags` |
|---|---|---|
| `knowledge/work-history/` | **Work History** | `employer`, `role`, `start` (`YYYY-MM`) required; `end` (`YYYY-MM`, omitted for a current role), `location`, `skills` optional |
| `knowledge/projects/` | **Portfolio Projects** | `summary` required; `tech`, `year`, `links` (list of `label` + `url`) optional |
| `knowledge/stories/` | **Project Stories** | `questions` (at least one behavioural question) required; `related_to`, `skills` optional |
| `knowledge/personal/` | **Personal Notes** | none |

Ingest skips `README.md` and templates (file names starting with `_`, or exactly `template.md`; the system prompt's Work History loader skips them too), and never embeds `personality.md`, `off-limits.md` or `faq.yaml`. Each stored chunk carries the front matter as metadata, plus `source` (path relative to `knowledge/`), `content_type`, `heading` and `chunk_index`. Chunking follows [ADR-0003](adr/0003-heading-based-chunking.md). Run it locally with `uv run mochkai-ingest --show-chunks` (or `scripts/ingest.py`); until the S3 Vectors store exists it writes to an in-memory store, so a run reports what would be stored. `--embedder titan` uses Titan v2 on Bedrock instead of the offline fake.

![Ingest pipeline](diagrams/ingest-pipeline.png)

### FAQ rules

`knowledge/faq.yaml`, written by the Owner, holds the **FAQ Rules** (`src/mochkai/fallback/`). It is validated on load (Pydantic): unknown keys are rejected, ids must be unique lowercase slugs, every rule needs at least one phrase with a letter or digit and a non-empty answer, and link URLs must be http(s). A malformed file stops startup with a message naming the file and the rule; a missing file means no rules.

```yaml
version: 1
rules:
  - id: tech-stack            # unique slug
    match:                    # keyword phrases; any one triggers the rule
      - "tech stack"
      - "technologies"
    answer: "..."             # markdown, third person about the Owner
    links:                    # optional
      - label: "GitHub"
        url: "https://github.com/..."
```

Matching is deterministic and uses plain phrases, not regexes, so the file stays safe and easy to edit:

- The Visitor's message and each phrase are normalized the same way: Unicode NFKC, lowercase, apostrophes removed ("what's" becomes "whats"), other punctuation turned into spaces, whitespace collapsed.
- A phrase matches when its words appear in the message next to each other, as whole words ("stack" does not match "haystack").
- Only messages of at most `MOCHKAI_FAQ_MAX_WORDS` words (default 12) are checked, so a long, complex question that happens to contain a keyword still reaches the `assistant`.
- Rules are checked in file order; the first rule with a matching phrase wins.

## 6. Proposed repository layout

```
mochkai-chat-agent/
├── knowledge/              # the Knowledge Base (markdown + front matter)
│   ├── work-history/
│   ├── projects/
│   ├── stories/
│   ├── personal/
│   ├── personality.md
│   ├── off-limits.md
│   └── faq.yaml
├── src/mochkai/
│   ├── graph/              # state, nodes, edges, compiled graph
│   ├── tools/              # search_knowledge
│   ├── knowledge/          # loading, chunking, VectorStore interface
│   ├── fallback/           # keyword router + responder
│   └── api/                # FastAPI app + Lambda handler
├── scripts/ingest.py
├── infra/                  # CDK app (Python)
├── evals/                  # golden question set
├── tests/
└── docs/                   # design, ADRs, diagrams
```

## 7. Tooling

Python 3.13 · **uv** (packages and Python version) · **ruff** (lint and format) · **pyright** strict (types) · **pytest** (tests) · **Pydantic** (state, settings) · LangGraph + `langchain-aws` · FastAPI · AWS CDK v2 (Python).

## 8. Quality and evaluation

- Unit tests with pytest for nodes, tools, router rules and chunking.
- A **golden question set** of about 50 Visitor questions, each with expected facts, an expected Contact Redirect, or an expected decline. It runs as an evaluation suite, with LangSmith used to inspect failures.
- Every Off-limits item has at least one eval case.

## 9. Showing the graph in the portfolio

1. **Static:** a script exports the compiled graph as Mermaid at build time, and the portfolio renders it.
2. **Live:** the API streams node and tool events alongside tokens. The chat UI's "how I answered" panel highlights the active node and lists the Knowledge Base sources it retrieved.

## 10. Milestones

1. **Local command-line chat:** a LangGraph graph using the Personality Profile and Work History directly in the prompt (no RAG yet).
2. **Knowledge Base and RAG:** the markdown files, chunking, Titan embeddings, S3 Vectors and the `search_knowledge` tool.
3. **Router and Fallback Responder:** FAQ rules, conditional edges, and the kill-switch path.
4. **API:** FastAPI streaming endpoint with the DynamoDB checkpointer, run locally against real AWS.
5. **Deploy with CDK:** Lambda, S3 Vectors, DynamoDB, Budgets, SNS and the kill switch, plus the static graph export.
6. **Portfolio integration:** the chat UI, Turnstile, and the live "how I answered" panel.
7. **Evals and polish:** the golden set, LangSmith review and cost tuning.

### Who writes what

Claude Code and its sub-agents implement everything, including the graph and the CDK stacks, working from the spec and tickets in GitHub Issues. The Owner reviews and decides. Speed of delivery comes first; learning the internals is deferred to a later pass.

## 11. UI design system

The chat UI lives in the portfolio repo, and its components follow the portfolio's visual language. Record here the UI decisions this project owns once they're made (milestone 6): the chat widget layout, the "how I answered" panel, streaming and loading states, and accessibility requirements.

## 12. Open questions (decide at the relevant milestone)

- ~~Chunking strategy and chunk size for the Knowledge Base (M2).~~ **Decided:** chunk by heading, about 500 tokens per chunk (estimated as characters / 4), splitting long sections on paragraphs. See [ADR-0003](adr/0003-heading-based-chunking.md) and section 5.
- ~~Format of the FAQ keyword rules and how the router matches them (M3).~~ **Decided:** `knowledge/faq.yaml` (version 1) lists rules with an id, keyword phrases, a markdown answer and optional links, validated on load. A rule matches when one of its phrases appears as whole, contiguous words in a normalized message of at most 12 words; rules are checked in file order, no regexes. See section 5, "FAQ rules".
- Concrete limits: max message length, turns per conversation, requests per IP per hour (M4).
- API contract: request and response shape, and the SSE event types used for the live panel (M4/M6).
- Lambda authorizer for the Turnstile check (moving verification into API Gateway) versus keeping it in the Chat API (M5).
- Custom domain for the API, and the CORS origins once the portfolio host is chosen (M5/M6).
