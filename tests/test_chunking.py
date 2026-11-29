import re

from doc_chunker.chunking import fixed_chunks, layout_chunks, parse_blocks
from doc_chunker.eval import load_corpus

CORPUS = load_corpus()


def test_parse_block_kinds():
    text = "# T\n\nintro line\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```py\nx = 1\n\ny = 2\n```\n\n- one\n- two\n"
    kinds = [b.kind for b in parse_blocks(text)]
    assert kinds == ["heading", "paragraph", "table", "code", "list"]


def test_code_block_with_blank_line_stays_whole():
    text = "# T\n\n```py\nx = 1\n\ny = 2\n```\n"
    chunks = layout_chunks(text, max_chars=20)
    assert len(chunks) == 1 and "x = 1\n\ny = 2" in chunks[0].content


def test_every_table_and_code_block_in_corpus_is_in_a_single_chunk():
    for doc, text in CORPUS.items():
        chunks = layout_chunks(text, max_chars=250)
        for b in parse_blocks(text):
            if b.kind in ("table", "code", "list"):
                assert any(b.text in c.content for c in chunks), (doc, b.text[:40])


def test_fixed_chunker_does_cut_structures_so_the_comparison_means_something():
    cut = 0
    for text in CORPUS.values():
        chunks = fixed_chunks(text, 250)
        for b in parse_blocks(text):
            if b.kind in ("table", "code") and not any(b.text in c.content for c in chunks):
                cut += 1
    assert cut >= 3


def test_chunks_never_cross_a_heading():
    for text in CORPUS.values():
        for c in layout_chunks(text, 400):
            assert not re.search(r"^#{1,6}\s", c.content, re.M)


def test_heading_path_is_tracked():
    text = "# Top\n\n## Mid\n\n### Leaf\n\nbody text here\n\n## Next\n\nother body\n"
    paths = [c.heading_path for c in layout_chunks(text)]
    assert paths == ["Top > Mid > Leaf", "Top > Next"]


def test_long_paragraph_splits_between_sentences_under_the_limit():
    sents = [f"Sentence number {i} talks about queue leases and workers." for i in range(12)]
    text = "# T\n\n" + " ".join(sents) + "\n"
    chunks = layout_chunks(text, max_chars=200, min_chars=60)
    assert len(chunks) >= 3
    for c in chunks:
        assert len(c.content) <= 200 + 60
        assert c.content.endswith(".")
    assert " ".join(c.content for c in chunks).count("Sentence number") == 12


def test_atomic_block_larger_than_max_is_kept_whole():
    rows = "\n".join(f"| row{i} | value{i} |" for i in range(40))
    chunks = layout_chunks("# T\n\n" + rows + "\n", max_chars=100)
    assert len(chunks) == 1 and chunks[0].kind == "table"


def test_semantic_boundary_closes_chunk_on_topic_shift():
    a = "Queue leases hide a job from other workers while a worker processes the job lease. " * 2
    b = "Invoices list the plan price and the refund policy for annual billing customers. " * 2
    text = f"# T\n\n{a.strip()}\n\n{b.strip()}\n"
    chunks = layout_chunks(text, max_chars=2000, min_chars=100, semantic_threshold=0.3)
    assert len(chunks) == 2
    assert "lease" in chunks[0].content and "Invoices" in chunks[1].content


def test_fixed_chunks_overlap_and_cover_text():
    text = "".join(chr(97 + i % 26) for i in range(1000))
    chunks = fixed_chunks(text, 300, 50)
    assert chunks[0].content == text[:300]
    assert chunks[1].content[:50] == chunks[0].content[-50:]
    assert chunks[-1].content.endswith(text[-10:])


def test_chunking_is_deterministic():
    t = CORPUS["runbook.md"]
    assert [c.content for c in layout_chunks(t)] == [c.content for c in layout_chunks(t)]
