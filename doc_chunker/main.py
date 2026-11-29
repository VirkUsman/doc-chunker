from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from .store import Store, init_schema

Strategy = Literal["fixed", "layout"]


class IngestRequest(BaseModel):
    doc_id: str
    text: str = Field(min_length=1)
    strategy: Strategy = "layout"
    max_chars: int = Field(default=400, ge=100, le=4000)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    strategy: Strategy = "layout"
    mode: Literal["vector", "keyword", "hybrid"] = "hybrid"
    k: int = Field(default=5, ge=1, le=50)


def create_app(database_url: str | None = None) -> FastAPI:
    url = database_url or os.environ.get("DATABASE_URL", "postgresql://dc:dc@localhost:5432/dc")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_schema(url)
        pool = ConnectionPool(
            url, min_size=1, max_size=8, kwargs={"row_factory": dict_row}, open=True
        )
        pool.wait()
        app.state.store = Store(pool)
        yield
        pool.close()

    app = FastAPI(title="doc-chunker", lifespan=lifespan)

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/documents")
    def ingest(req: IngestRequest):
        n = app.state.store.ingest(req.doc_id, req.text, req.strategy, req.max_chars)
        return {"doc_id": req.doc_id, "strategy": req.strategy, "chunks": n}

    @app.post("/search")
    def search(req: SearchRequest):
        rows = app.state.store.search(req.query, req.strategy, req.mode, req.k)
        return {
            "results": [
                {
                    "chunk_id": r["id"],
                    "doc_id": r["doc_id"],
                    "heading_path": r["heading_path"],
                    "kind": r["kind"],
                    "score": float(r["score"]),
                    "content": r["content"],
                }
                for r in rows
            ]
        }

    return app


app = create_app()
