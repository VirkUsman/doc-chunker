"""Retrieval evaluation: fixed-size vs layout-aware chunking on the bundled corpus.

A chunk is relevant to a query when it comes from the gold document and contains EVERY
string in the query's `must` list (the whole answer sits in one chunk). The loose
variant only needs the first string, so it measures retrieval of the right region even when
the chunker cut the answer in two.

  python -m doc_chunker.eval --database-url postgresql://... --max-chars 400
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .chunking import chunk
from .store import Store, init_schema

CORPUS = Path(__file__).parent / "corpus"
KS = (1, 3, 5)


def load_corpus() -> dict[str, str]:
    return {p.name: p.read_text() for p in sorted(CORPUS.glob("*.md"))}


def load_queries() -> list[dict]:
    return json.loads((CORPUS / "queries.json").read_text())


def is_relevant(row: dict, q: dict, strict: bool) -> bool:
    if row["doc_id"] != q["doc"]:
        return False
    musts = q["must"] if strict else q["must"][:1]
    return all(m in row["content"] for m in musts)


def metrics(ranked: list[list[bool]]) -> dict:
    n = len(ranked)
    out = {}
    for k in KS:
        out[f"recall@{k}"] = sum(any(r[:k]) for r in ranked) / n
    rr = []
    for r in ranked:
        rr.append(next((1.0 / (i + 1) for i, hit in enumerate(r) if hit), 0.0))
    out["mrr"] = sum(rr) / n
    return out


def answerable(strategy: str, corpus: dict[str, str], queries: list[dict], max_chars: int) -> float:
    chunks = {d: chunk(t, strategy, max_chars) for d, t in corpus.items()}
    ok = sum(any(all(m in c.content for m in q["must"]) for c in chunks[q["doc"]]) for q in queries)
    return ok / len(queries)


def run(store: Store, max_chars: int = 400) -> dict:
    corpus, queries = load_corpus(), load_queries()
    store.clear()
    counts = {}
    for strategy in ("fixed", "layout"):
        counts[strategy] = sum(
            store.ingest(doc, text, strategy, max_chars) for doc, text in corpus.items()
        )
    results = {}
    for strategy in ("fixed", "layout"):
        for mode in ("vector", "keyword", "hybrid"):
            strict, loose = [], []
            for q in queries:
                rows = store.search(q["query"] if "query" in q else q["q"], strategy, mode, max(KS))
                strict.append([is_relevant(r, q, True) for r in rows])
                loose.append([is_relevant(r, q, False) for r in rows])
            results[f"{strategy}/{mode}"] = {
                "strict": metrics(strict),
                "loose": metrics(loose),
            }
    return {
        "max_chars": max_chars,
        "queries": len(queries),
        "chunks": counts,
        "answerable": {s: answerable(s, corpus, queries, max_chars) for s in ("fixed", "layout")},
        "results": results,
    }


def render(rep: dict) -> str:
    lines = [
        f"max_chars={rep['max_chars']}  queries={rep['queries']}  chunks={rep['chunks']}",
        "answer fits in one chunk: "
        + ", ".join(f"{s}={v:.3f}" for s, v in rep["answerable"].items()),
        "",
        "| chunking | retrieval | recall@1 | recall@3 | recall@5 | MRR "
        "| loose recall@5 | loose MRR |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for key, r in rep["results"].items():
        s, lo = r["strict"], r["loose"]
        strat, mode = key.split("/")
        lines.append(
            f"| {strat} | {mode} | {s['recall@1']:.3f} | {s['recall@3']:.3f} | {s['recall@5']:.3f}"
            f" | {s['mrr']:.3f} | {lo['recall@5']:.3f} | {lo['mrr']:.3f} |"
        )
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    ap.add_argument("--max-chars", type=int, nargs="+", default=[400])
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    init_schema(a.database_url)
    pool = ConnectionPool(
        a.database_url, min_size=1, max_size=4, kwargs={"row_factory": dict_row}, open=True
    )
    store = Store(pool)
    for mc in a.max_chars:
        rep = run(store, mc)
        print(json.dumps(rep, indent=2) if a.json else render(rep))
        print()
    pool.close()


if __name__ == "__main__":
    main()
