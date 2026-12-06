# Chunk the Knowledge Base by heading, about 500 tokens, with an estimated token count

Knowledge Base files are split into chunks at every markdown heading, and each section becomes one chunk if it fits in about 500 tokens. A longer section is split on paragraph boundaries (then on word boundaries for a single oversized paragraph), packing greedily up to the budget. Small sections are not merged. Every chunk's text starts with the file's title and its heading path (for example `Senior Engineer at Acme Corp — Highlights > Checkout rewrite`), so a chunk makes sense on its own when it is embedded and when the Assistant reads it. Tokens are estimated as one per four characters, with no tokenizer. Chunk ids are `<source path>#<chunk index>`, and a source's old records are deleted before its new ones are upserted.

The Owner writes the Knowledge Base by hand, so headings already mark the boundaries of one role, one project section or one step of a Project Story. Following them keeps each retrieved chunk on a single topic and makes the effect of an edit easy to predict: editing a section changes that section's chunk, and removing a section removes its chunk on the next ingest.

## Considered Options

- **Fixed-size windows with overlap** (for example 500 tokens with 50 of overlap): ignore the structure the Owner wrote, cut sentences and sections in half, and change many chunk ids for a small edit.
- **Merging small neighbouring sections up to the budget**: fewer, denser chunks, but a chunk would mix topics (two employers' highlights) and one edit would shift the boundaries of its neighbours. With a few dozen hand-written files the number of chunks does not matter for cost.
- **An exact tokenizer** (tiktoken, or the Titan tokenizer): Titan v2 has no published offline tokenizer, tiktoken's vocabulary is a different model's and it downloads its vocabulary on first use. The budget only has to be approximate (Titan v2 accepts up to 8,192 tokens), so `len(text) / 4` is enough and keeps ingest offline and dependency-free.

## Consequences

- Very short sections produce small chunks. The title and heading header gives them enough context to embed well; if retrieval quality suffers, merging can be revisited with the eval set.
- Chunk ids depend on chunk order, so inserting a section renumbers the chunks after it. That is harmless because ingest always replaces all of a source's records.
- The estimate over-counts for code and under-counts for some non-English text; the 500-token target leaves ample room under Titan's input limit either way.
