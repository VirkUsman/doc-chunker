# doc-chunker

Layout-aware document chunking with hybrid retrieval, backed by Postgres and pgvector, plus an evaluation pipeline that measures what the chunking choice does to retrieval.

FastAPI service. No paid API and no model download: embeddings are a deterministic local hashed TF-IDF style vector.

## How it works

Chunking (`doc_chunker/chunking.py`):

- `fixed`: baseline. A sliding window over the raw text with a 50 character overlap.
- `layout`: parses Markdown into blocks (heading, paragraph, list, table, fenced code). Tables, code blocks and lists are atomic and are never cut, even when larger than the size limit. A chunk never crosses a heading and carries its heading path (`Security > Rotating a signing key`), which is also indexed. Paragraphs are packed while they fit. A chunk closes early when the next paragraph is far from it semantically (cosine of the local embedding under a threshold). A paragraph longer than the limit is split between sentences, and each cut is moved to the weakest semantic link within one sentence of the size boundary.

Embedding (`doc_chunker/embed.py`): lowercase, stopword removal, light stemming, unigrams and bigrams hashed with blake2b into 384 signed buckets, sublinear term frequency, L2 normalised. Deterministic across machines.

Storage (`doc_chunker/schema.sql`): `chunks` with a `vector(384)` column and an HNSW cosine index, and `chunk_terms` holding term frequencies for keyword scoring. Both chunkings live side by side, selected by a `strategy` column.

Retrieval (`doc_chunker/store.py`):

- vector: pgvector cosine distance.
- keyword: Okapi BM25 (k1 1.2, b 0.75) computed in one SQL statement over `chunk_terms`.
- hybrid: reciprocal rank fusion (k = 60) of the top 4k from each list.

## API

```
docker compose up -d --build            # API on 127.0.0.1:8000, change with API_PORT
curl -X POST localhost:8000/documents -H 'content-type: application/json' \
  -d '{"doc_id":"runbook","text":"# Title\n\n1. step one\n2. step two","strategy":"layout"}'
curl -X POST localhost:8000/search -H 'content-type: application/json' \
  -d '{"query":"step two","mode":"hybrid","k":3}'
```

`mode` is `vector`, `keyword` or `hybrid`. `strategy` is `fixed` or `layout`.

## Tests

27 tests against real Postgres with pgvector (`pgvector/pgvector:pg16`). Locally the fixture starts a container on a random host port and removes it after. In CI the service container is used.

```
python3.11 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/ruff check . && .venv/bin/pytest -q
```

Result on this machine: 27 passed, ruff clean. They cover block parsing, atomic blocks across the whole corpus, headings never crossed, semantic splitting, the SQL BM25 score checked against a Python reference to 1e-9, RRF arithmetic, strategy isolation, the HTTP API, and the eval pipeline.

## Evaluation

Corpus: six Markdown docs (about 10 KB) for an invented job-queue product, with tables, numbered procedures, lists and code. 36 hand-written queries, each paraphrased away from the document wording where practical, each with a gold document and one or more exact strings that make up the answer.

A chunk is relevant when it comes from the gold document and contains every answer string. So an answer that a chunker cut across two chunks cannot be found by any retriever. The "loose" columns only require the first answer string, which measures finding the right region even when the answer was cut.

```
scripts/run_eval.sh --max-chars 250 400 800     # starts a pgvector container, runs, removes it
```

Measured on an Apple Silicon Mac (10 cores), 36 queries, one run (the pipeline is deterministic, so a rerun gives the same numbers).

Max chunk size 400 characters (chunks: 29 fixed, 39 layout). The whole answer fits in one chunk for 75.0% of queries with fixed chunking and 100% with layout.

| chunking | retrieval | recall@1 | recall@3 | recall@5 | MRR | loose recall@5 | loose MRR |
|---|---|---|---|---|---|---|---|
| fixed | vector | 0.306 | 0.583 | 0.639 | 0.444 | 0.889 | 0.667 |
| fixed | keyword | 0.417 | 0.611 | 0.667 | 0.517 | 0.917 | 0.739 |
| fixed | hybrid | 0.361 | 0.611 | 0.667 | 0.494 | 0.917 | 0.712 |
| layout | vector | 0.500 | 0.833 | 0.917 | 0.663 | 0.917 | 0.663 |
| layout | keyword | 0.611 | 0.972 | 1.000 | 0.779 | 1.000 | 0.779 |
| layout | hybrid | 0.583 | 0.917 | 0.944 | 0.738 | 0.944 | 0.738 |

Other sizes, strict MRR (recall@5 in brackets):

| max chars | answer fits: fixed / layout | fixed hybrid | layout hybrid | fixed keyword | layout keyword |
|---|---|---|---|---|---|
| 250 | 0.667 / 0.944 | 0.406 (0.583) | 0.649 (0.889) | 0.434 (0.583) | 0.657 (0.917) |
| 400 | 0.750 / 1.000 | 0.494 (0.667) | 0.738 (0.944) | 0.517 (0.667) | 0.779 (1.000) |
| 800 | 0.889 / 1.000 | 0.750 (0.889) | 0.836 (0.944) | 0.787 (0.889) | 0.844 (1.000) |

What the numbers say:

- Layout-aware chunking beats fixed-size at every size and retrieval mode tested on strict recall@5 and MRR. The gap is widest at small sizes and shrinks at 800, where a fixed window rarely cuts a short table.
- Hybrid did not beat BM25 alone here. Keyword was equal or better than hybrid at all three sizes. The hashed vector is weaker than BM25 on a corpus this small and this term-heavy, and fusing a weaker list in drags the result down slightly. Hybrid should help more with a real embedding model and paraphrase-heavy queries, which this repo does not test.
- Loose scores for fixed chunking are much higher than strict ones, which is the cut-answer effect isolated: the retriever finds the right place and the chunk does not hold the whole answer.

Limits of this evaluation: 36 queries on a 10 KB corpus is small, so a difference of one query moves recall@5 by 0.028. The corpus and queries were written by the same person who wrote the chunker. There is no confidence interval. Treat the direction as solid and the third decimal as noise.

## Trade-offs

- The embedding is lexical. It handles word overlap and light stemming, not synonyms. Swapping `embed.py` for a sentence-transformer model changes the vector size in `schema.sql` and nothing else.
- Atomic blocks can exceed the size limit. That is intended, but a very large table becomes one very large chunk.
- Only Markdown is parsed. HTML and PDF would need a converter in front.
- BM25 statistics (document count, average length, document frequency) are computed in SQL per query. Fine for thousands of chunks, a materialised stats table would be needed at millions.

## License

MIT
