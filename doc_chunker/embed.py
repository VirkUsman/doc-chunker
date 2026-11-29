"""Deterministic local embedding: hashed, sign-flipped, sublinear-tf unigrams and bigrams.

No model download and no network. Same text always gives the same vector, on any
machine, because hashing uses blake2b and not Python's salted hash().
"""

from __future__ import annotations

import hashlib
import math
import re

DIM = 384

_TOKEN = re.compile(r"[a-z0-9_]+")
STOPWORDS = frozenset(
    "a an and are as at be but by can do does for from has have how i if in into is it its "
    "me my no not of on or so than that the their then there these this to up was what when "
    "which who will with you your".split()
)


def _stem(w: str) -> str:
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    for suf in ("ing", "ed"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            w = w[: -len(suf)]
            break
    if len(w) > 4 and w.endswith("e"):
        w = w[:-1]
    return w


def tokens(text: str) -> list[str]:
    return [_stem(w) for w in _TOKEN.findall(text.lower()) if w not in STOPWORDS]


def _bucket(feature: str) -> tuple[int, float]:
    h = hashlib.blake2b(feature.encode(), digest_size=8).digest()
    n = int.from_bytes(h, "big")
    return n % DIM, 1.0 if (n >> 40) & 1 else -1.0


def embed(text: str) -> list[float]:
    toks = tokens(text)
    counts: dict[str, int] = {}
    for t in toks:
        counts[t] = counts.get(t, 0) + 1
    for a, b in zip(toks, toks[1:], strict=False):
        k = f"{a} {b}"
        counts[k] = counts.get(k, 0) + 1
    vec = [0.0] * DIM
    for feat, c in counts.items():
        i, s = _bucket(feat)
        weight = 0.5 if " " in feat else 1.0
        vec[i] += s * weight * (1.0 + math.log(c))
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0:
        return vec
    return [x / norm for x in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))


def to_pgvector(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"
