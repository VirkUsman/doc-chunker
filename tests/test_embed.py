import math

from doc_chunker.embed import DIM, cosine, embed, tokens


def test_deterministic_and_unit_norm():
    a, b = embed("rotate the signing key"), embed("rotate the signing key")
    assert a == b
    assert len(a) == DIM
    assert math.isclose(math.sqrt(sum(x * x for x in a)), 1.0, rel_tol=1e-9)


def test_empty_text_gives_zero_vector():
    assert embed("the of and") == [0.0] * DIM


def test_related_text_scores_higher_than_unrelated():
    q = embed("how to rotate the signing key")
    near = embed("Rotating a signing key: generate a new key and revoke the old key")
    far = embed("Overage on Team is billed per extra million jobs")
    assert cosine(q, near) > cosine(q, far) + 0.1


def test_stemming_and_stopwords():
    assert tokens("The workers are leasing jobs") == ["worker", "leas", "job"]
