"""Two chunkers: a fixed-size baseline and a layout-aware one.

Layout-aware rules:
  * a heading path (H1 > H2 > H3) is tracked and stored with every chunk
  * tables, fenced code blocks and lists are atomic: never cut, even if larger than max_chars
  * paragraphs are packed into a chunk while it fits, and a chunk also closes early when the
    next paragraph is semantically far from it (cosine of hashed embeddings under a threshold)
  * a paragraph longer than max_chars is split between sentences, at the weakest semantic
    boundary near the limit
  * a chunk never crosses a heading
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .embed import cosine, embed

HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9`])")


@dataclass
class Block:
    kind: str  # heading, paragraph, list, table, code
    text: str
    path: tuple[str, ...]


@dataclass
class Chunk:
    content: str
    heading_path: str
    kind: str  # text, list, table, code, mixed
    index: int = 0

    @property
    def indexed_text(self) -> str:
        return f"{self.heading_path}\n{self.content}" if self.heading_path else self.content


def parse_blocks(text: str) -> list[Block]:
    lines = text.splitlines()
    blocks: list[Block] = []
    path: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = HEADING.match(line)
        if m:
            level = len(m.group(1))
            path = path[: level - 1]
            while len(path) < level - 1:
                path.append("")
            path.append(m.group(2))
            blocks.append(Block("heading", line.strip(), tuple(p for p in path if p)))
            i += 1
            continue
        cur = tuple(p for p in path if p)
        if FENCE.match(line):
            fence = FENCE.match(line).group(1)
            j = i + 1
            while j < len(lines) and not lines[j].lstrip().startswith(fence):
                j += 1
            j = min(j + 1, len(lines))
            blocks.append(Block("code", "\n".join(lines[i:j]), cur))
            i = j
            continue
        if TABLE_ROW.match(line):
            j = i
            while j < len(lines) and TABLE_ROW.match(lines[j]):
                j += 1
            blocks.append(Block("table", "\n".join(lines[i:j]), cur))
            i = j
            continue
        if LIST_ITEM.match(line):
            j = i
            while j < len(lines) and lines[j].strip() and not HEADING.match(lines[j]):
                if FENCE.match(lines[j]) or TABLE_ROW.match(lines[j]):
                    break
                j += 1
            blocks.append(Block("list", "\n".join(lines[i:j]), cur))
            i = j
            continue
        j = i
        while (
            j < len(lines)
            and lines[j].strip()
            and not HEADING.match(lines[j])
            and not FENCE.match(lines[j])
            and not TABLE_ROW.match(lines[j])
        ):
            j += 1
        blocks.append(Block("paragraph", "\n".join(lines[i:j]), cur))
        i = j
    return blocks


def fixed_chunks(text: str, max_chars: int = 400, overlap: int = 50) -> list[Chunk]:
    """Baseline: slide a window over the raw text, ignoring structure."""
    out: list[Chunk] = []
    step = max(1, max_chars - overlap)
    for start in range(0, len(text), step):
        piece = text[start : start + max_chars].strip()
        if piece:
            out.append(Chunk(piece, "", "text", len(out)))
        if start + max_chars >= len(text):
            break
    return out


def _split_paragraph(text: str, max_chars: int, min_chars: int) -> list[str]:
    sents = [s.strip() for s in SENTENCE_END.split(text.replace("\n", " ")) if s.strip()]
    if len(sents) <= 1:
        return [text]
    embs = [embed(s) for s in sents]
    pieces: list[list[int]] = []
    cur: list[int] = []
    size = 0
    for idx, s in enumerate(sents):
        if cur and size + len(s) + 1 > max_chars:
            pieces.append(cur)
            cur, size = [], 0
        cur.append(idx)
        size += len(s) + 1
    if cur:
        pieces.append(cur)
    # move each boundary to the weakest semantic link within one sentence either side
    for p in range(len(pieces) - 1):
        left, right = pieces[p], pieces[p + 1]
        best_cut, best_sim = len(left), None
        for cut in range(max(1, len(left) - 1), len(left) + 1):
            a = left[:cut]
            b = left[cut:] + right[:1]
            if not a or not b:
                continue
            sim = cosine(embs[a[-1]], embs[b[0]])
            ls = sum(len(sents[i]) for i in a)
            if ls < min_chars:
                continue
            if best_sim is None or sim < best_sim:
                best_cut, best_sim = cut, sim
        if best_cut != len(left):
            moved = left[best_cut:]
            pieces[p] = left[:best_cut]
            pieces[p + 1] = moved + right
    return [" ".join(sents[i] for i in pc) for pc in pieces if pc]


def layout_chunks(
    text: str,
    max_chars: int = 400,
    min_chars: int = 120,
    semantic_threshold: float = 0.08,
) -> list[Chunk]:
    blocks = parse_blocks(text)
    chunks: list[Chunk] = []
    cur: list[Block] = []
    cur_len = 0

    def flush() -> None:
        nonlocal cur, cur_len
        if not cur:
            return
        kinds = {b.kind for b in cur}
        kind = kinds.pop() if len(kinds) == 1 else "mixed"
        kind = "text" if kind == "paragraph" else kind
        chunks.append(
            Chunk(
                "\n\n".join(b.text for b in cur),
                " > ".join(cur[0].path),
                kind,
                len(chunks),
            )
        )
        cur, cur_len = [], 0

    for b in blocks:
        if b.kind == "heading":
            flush()
            continue
        if cur and b.path != cur[0].path:
            flush()
        atomic = b.kind in ("table", "code", "list")
        if b.kind == "paragraph" and len(b.text) > max_chars:
            flush()
            parts = _split_paragraph(b.text, max_chars, min_chars)
            for part in parts:
                cur = [Block("paragraph", part, b.path)]
                cur_len = len(part)
                flush()
            continue
        if cur and cur_len + len(b.text) + 2 > max_chars:
            flush()
        elif (
            cur
            and cur_len >= min_chars
            and b.kind == "paragraph"
            and cosine(embed("\n".join(x.text for x in cur)), embed(b.text)) < semantic_threshold
        ):
            flush()
        cur.append(b)
        cur_len += len(b.text) + 2
        if atomic and cur_len > max_chars:
            flush()
    flush()
    return chunks


def chunk(text: str, strategy: str, max_chars: int = 400) -> list[Chunk]:
    if strategy == "fixed":
        return fixed_chunks(text, max_chars)
    if strategy == "layout":
        return layout_chunks(text, max_chars)
    raise ValueError(f"unknown strategy {strategy!r}")
