"""Postgres + pgvector storage and the three retrieval modes."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import psycopg

from .chunking import Chunk, chunk
from .embed import embed, to_pgvector, tokens

SCHEMA = (Path(__file__).parent / "schema.sql").read_text()
RRF_K = 60
BM25_K1 = 1.2
BM25_B = 0.75

BM25_SQL = """
WITH stats AS (
    SELECT count(*)::float8 AS n, GREATEST(avg(tokens), 1)::float8 AS avgdl
    FROM chunks WHERE strategy = %(strategy)s
), df AS (
    SELECT ct.term, count(*)::float8 AS df
    FROM chunk_terms ct JOIN chunks c ON c.id = ct.chunk_id
    WHERE c.strategy = %(strategy)s AND ct.term = ANY(%(terms)s)
    GROUP BY ct.term
)
SELECT c.id, c.doc_id, c.idx, c.heading_path, c.kind, c.content,
       SUM(
         ln(1 + (s.n - df.df + 0.5) / (df.df + 0.5))
         * ct.tf * (%(k1)s + 1)
         / (ct.tf + %(k1)s * (1 - %(b)s + %(b)s * c.tokens / s.avgdl))
       ) AS score
FROM chunk_terms ct
JOIN chunks c ON c.id = ct.chunk_id
JOIN df ON df.term = ct.term
CROSS JOIN stats s
WHERE c.strategy = %(strategy)s AND ct.term = ANY(%(terms)s)
GROUP BY c.id, c.doc_id, c.idx, c.heading_path, c.kind, c.content
ORDER BY score DESC, c.id
LIMIT %(limit)s
"""

VECTOR_SQL = """
SELECT id, doc_id, idx, heading_path, kind, content,
       1 - (embedding <=> %(q)s::vector) AS score
FROM chunks WHERE strategy = %(strategy)s
ORDER BY embedding <=> %(q)s::vector, id
LIMIT %(limit)s
"""


def init_schema(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("SELECT pg_advisory_lock(727001)")
        try:
            c.execute(SCHEMA)
        finally:
            c.execute("SELECT pg_advisory_unlock(727001)")


def rrf(rankings: list[list[int]], k: int = RRF_K) -> list[tuple[int, float]]:
    """Reciprocal rank fusion over lists of ids, best first."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, ident in enumerate(ranking, start=1):
            scores[ident] = scores.get(ident, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


class Store:
    def __init__(self, pool):
        self.pool = pool

    def ingest(self, doc_id: str, text: str, strategy: str, max_chars: int = 400) -> int:
        chunks = chunk(text, strategy, max_chars)
        return self.ingest_chunks(doc_id, strategy, chunks)

    def ingest_chunks(self, doc_id: str, strategy: str, chunks: list[Chunk]) -> int:
        with self.pool.connection() as conn:
            with conn.transaction():
                conn.execute(
                    "DELETE FROM chunks WHERE doc_id = %s AND strategy = %s", (doc_id, strategy)
                )
                for ch in chunks:
                    toks = tokens(ch.indexed_text)
                    row = conn.execute(
                        "INSERT INTO chunks (doc_id, strategy, idx, heading_path, kind, content,"
                        " tokens, embedding) VALUES (%s,%s,%s,%s,%s,%s,%s,%s::vector) RETURNING id",
                        (
                            doc_id,
                            strategy,
                            ch.index,
                            ch.heading_path,
                            ch.kind,
                            ch.content,
                            max(len(toks), 1),
                            to_pgvector(embed(ch.indexed_text)),
                        ),
                    ).fetchone()
                    cid = row["id"]
                    with conn.cursor() as cur:
                        cur.executemany(
                            "INSERT INTO chunk_terms (chunk_id, term, tf) VALUES (%s,%s,%s)",
                            [(cid, t, n) for t, n in Counter(toks).items()],
                        )
        return len(chunks)

    def clear(self) -> None:
        with self.pool.connection() as conn:
            conn.execute("TRUNCATE chunks CASCADE")

    def vector_search(self, query: str, strategy: str, limit: int) -> list[dict]:
        with self.pool.connection() as conn:
            return conn.execute(
                VECTOR_SQL, {"q": to_pgvector(embed(query)), "strategy": strategy, "limit": limit}
            ).fetchall()

    def keyword_search(self, query: str, strategy: str, limit: int) -> list[dict]:
        terms = sorted(set(tokens(query)))
        if not terms:
            return []
        with self.pool.connection() as conn:
            return conn.execute(
                BM25_SQL,
                {"strategy": strategy, "terms": terms, "limit": limit, "k1": BM25_K1, "b": BM25_B},
            ).fetchall()

    def search(self, query: str, strategy: str, mode: str = "hybrid", k: int = 5) -> list[dict]:
        pool_size = max(k * 4, 20)
        if mode == "vector":
            return self.vector_search(query, strategy, k)
        if mode == "keyword":
            return self.keyword_search(query, strategy, k)
        if mode != "hybrid":
            raise ValueError(f"unknown mode {mode!r}")
        v = self.vector_search(query, strategy, pool_size)
        kw = self.keyword_search(query, strategy, pool_size)
        by_id = {r["id"]: r for r in v + kw}
        fused = rrf([[r["id"] for r in v], [r["id"] for r in kw]])
        return [{**by_id[i], "score": s} for i, s in fused[:k]]
