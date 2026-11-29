import pytest
from fastapi.testclient import TestClient

from doc_chunker.eval import load_corpus, run
from doc_chunker.main import create_app


@pytest.fixture()
def client(db_url, store):
    with TestClient(create_app(db_url)) as c:
        yield c


def test_ingest_and_search_modes(client):
    text = load_corpus()["security.md"]
    r = client.post(
        "/documents", json={"doc_id": "security.md", "text": text, "strategy": "layout"}
    )
    assert r.status_code == 200 and r.json()["chunks"] >= 4
    for mode in ("vector", "keyword", "hybrid"):
        r = client.post("/search", json={"query": "rotate signing key", "mode": mode, "k": 3})
        assert r.status_code == 200
        res = r.json()["results"]
        assert res and res[0]["doc_id"] == "security.md"
        assert "Rotating a signing key" in res[0]["heading_path"]


def test_validation_errors(client):
    assert client.post("/search", json={"query": "", "k": 3}).status_code == 422
    assert client.post("/search", json={"query": "x", "mode": "nope"}).status_code == 422
    assert (
        client.post("/documents", json={"doc_id": "a", "text": "x", "strategy": "zz"}).status_code
        == 422
    )


def test_search_empty_index(client):
    assert client.post("/search", json={"query": "anything"}).json() == {"results": []}


def test_health(client):
    assert client.get("/health").json() == {"ok": True}


def test_eval_pipeline_layout_beats_fixed(store):
    rep = run(store, 400)
    assert rep["queries"] == 36
    assert rep["answerable"]["layout"] == 1.0
    assert rep["answerable"]["fixed"] < rep["answerable"]["layout"]
    for r in rep["results"].values():
        for m in r["strict"].values():
            assert 0.0 <= m <= 1.0
    for mode in ("vector", "keyword", "hybrid"):
        lay = rep["results"][f"layout/{mode}"]["strict"]
        fix = rep["results"][f"fixed/{mode}"]["strict"]
        assert lay["mrr"] > fix["mrr"]
        assert lay["recall@5"] > fix["recall@5"]
