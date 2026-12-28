import numpy as np
import pytest

from florilegium import embed

TEXTS = ["Does water freeze all at once?", "Quantum error correction\n" + "We study surface codes. " * 40,
         "A very long abstract. " * 300, "Gene networks\nHow does a cell remember what type it is?"]


def test_mac_vectors_match_supabase(monkeypatch):
    """Search queries are embedded on Supabase and papers here, so both must agree."""
    pytest.importorskip("mlx.core")
    monkeypatch.setenv("EMBED_BACKEND", "mlx")
    ours = embed.encode(TEXTS)
    monkeypatch.setenv("EMBED_BACKEND", "onnx")
    assert np.sum(ours * embed.encode(TEXTS), axis=1).min() > 0.9999


def test_padding_and_order_do_not_change_a_vector():
    together = embed.encode(TEXTS)
    alone = np.vstack([embed.encode([t]) for t in TEXTS])
    assert np.sum(together * alone, axis=1).min() > 0.9999
