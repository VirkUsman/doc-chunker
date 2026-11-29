import math
from collections import Counter

from doc_chunker.chunking import Chunk
from doc_chunker.embed import tokens
from doc_chunker.store import BM25_B, BM25_K1, rrf


def test_rrf_math_and_order():
    out = dict(rrf([[1, 2, 3], [3, 1, 4]], k=60))
    assert math.isclose(out[1], 1 / 61 + 1 / 62)
    assert math.isclose(out[3], 1 / 63 + 1 / 61)
    assert math.isclose(out[4], 1 / 63)
    assert [i for i, _ in rrf([[1, 2, 3], [3, 1, 4]])][:2] == [1, 3]


def mk(store, docs, strategy="layout"):
    for doc, texts in docs.items():
        store.ingest_chunks(doc, strategy, [Chunk(t, "", "text", i) for i, t in enumerate(texts)])


def python_bm25(query, corpus):
    q = set(tokens(query))
    docs = {k: tokens(v) for k, v in corpus.items()}
    n = len(docs)
    avgdl = sum(len(v) for v in docs.values()) / n
    df = Counter(t for d in docs.values() for t in set(d) if t in q)
    scores = {}
    for k, d in docs.items():
        tf = Counter(d)
        s = 0.0
        for t in q:
            if t in tf:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += (
                    idf
                    * tf[t]
                    * (BM25_K1 + 1)
                    / (tf[t] + BM25_K1 * (1 - BM25_B + BM25_B * len(d) / avgdl))
                )
        if s:
            scores[k] = s
    return scores


def test_sql_bm25_matches_python_reference(store):
    corpus = {
        "a": "queue lease visibility timeout lease lease worker",
        "b": "billing plan refund annual plan",
        "c": "worker restart queue depth graph climbs with many extra filler words here today",
        "d": "unrelated gardening tomatoes",
    }
    mk(store, {k: [v] for k, v in corpus.items()})
    got = {
        r["doc_id"]: float(r["score"])
        for r in store.keyword_search("queue lease worker", "layout", 10)
    }
    want = python_bm25("queue lease worker", corpus)
    assert set(got) == set(want) == {"a", "c"}
    for k in want:
        assert math.isclose(got[k], want[k], rel_tol=1e-9)


def test_keyword_ranks_rarer_term_higher(store):
    mk(store, {"x": ["alpha common", "beta common", "gamma common", "delta rareterm common"]})
    rows = store.keyword_search("rareterm common", "layout", 4)
    assert rows[0]["content"].startswith("delta")


def test_vector_search_returns_nearest(store):
    mk(
        store,
        {
            "d": [
                "rotate the signing key every ninety days",
                "refund annual plan within thirty days",
            ]
        },
    )
    rows = store.vector_search("how often to rotate signing keys", "layout", 2)
    assert rows[0]["content"].startswith("rotate")
    assert rows[0]["score"] > rows[1]["score"]


def test_hybrid_surfaces_both_signals(store):
    mk(
        store,
        {
            "d": [
                "zyxwv unique token appears only here",
                "rotate signing keys on a schedule and revoke the old key",
                "plan prices and overage rates",
            ]
        },
    )
    rows = store.search("rotate signing key zyxwv", "layout", "hybrid", 3)
    top2 = {r["content"][:6] for r in rows[:2]}
    assert top2 == {"zyxwv ", "rotate"}


def test_reingest_replaces_and_strategies_are_isolated(store):
    mk(store, {"d": ["old text about leases"]}, "layout")
    mk(store, {"d": ["fixed copy about leases"]}, "fixed")
    mk(store, {"d": ["new text about leases"]}, "layout")
    layout = store.keyword_search("leases", "layout", 10)
    fixed = store.keyword_search("leases", "fixed", 10)
    assert [r["content"] for r in layout] == ["new text about leases"]
    assert [r["content"] for r in fixed] == ["fixed copy about leases"]


def test_empty_query_terms_return_nothing(store):
    mk(store, {"d": ["something"]})
    assert store.keyword_search("the of and", "layout", 5) == []
