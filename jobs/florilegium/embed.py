"""gte-small embeddings that match what Supabase's functions compute (tests/test_embed.py).

Two ways to run the same model: MLX on Apple chips (about 50 papers a second on an M1, for the
first load) and Supabase's own ONNX file everywhere else (about 10, plenty for one day's papers).
"""

import os
import time
from functools import lru_cache

import numpy as np
from pgvector import HalfVector

MODEL = 1  # gte-small; stored as a number to keep rows small
DIMS = 384
MAX_TOKENS = 512
BATCH = 32
CHUNK = 4096


def text_for(title: str, abstract: str) -> str:
    return f"{title}\n{abstract}"


@lru_cache(maxsize=1)
def _tokenizer():
    from huggingface_hub import hf_hub_download
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(hf_hub_download("Supabase/gte-small", "tokenizer.json"))
    tok.no_padding()
    tok.enable_truncation(MAX_TOKENS)
    return tok


@lru_cache(maxsize=1)
def _onnx():
    import onnxruntime
    from huggingface_hub import hf_hub_download

    session = onnxruntime.InferenceSession(
        hf_hub_download("Supabase/gte-small", "onnx/model.onnx"),
        providers=["CPUExecutionProvider"],
    )

    def forward(ids: np.ndarray, mask: np.ndarray) -> np.ndarray:
        ids, mask = ids.astype(np.int64), mask.astype(np.int64)
        feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        hidden = session.run(None, feed)[0]
        return (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)

    return forward


@lru_cache(maxsize=1)
def _mlx():
    import mlx.core as mx
    from huggingface_hub import hf_hub_download

    mx.set_cache_limit(1 << 30)
    weights = mx.load(hf_hub_download("thenlper/gte-small", "model.safetensors"))
    w = {k: v.astype(mx.float16) for k, v in weights.items() if mx.issubdtype(v.dtype, mx.floating)}

    def linear(x, name):
        return x @ w[f"{name}.weight"].T + w[f"{name}.bias"]

    def norm(x, name):
        return mx.fast.layer_norm(x, w[f"{name}.weight"], w[f"{name}.bias"], 1e-12)

    @mx.compile
    def bert(ids, mask):
        rows, length = ids.shape
        e = "embeddings"
        x = norm(
            w[f"{e}.word_embeddings.weight"][ids]
            + w[f"{e}.position_embeddings.weight"][:length]
            + w[f"{e}.token_type_embeddings.weight"][0],
            f"{e}.LayerNorm",
        )
        keep = mask[:, None, None, :].astype(mx.bool_)

        def heads(y):
            return y.reshape(rows, length, 12, 32).transpose(0, 2, 1, 3)

        for i in range(12):
            layer = f"encoder.layer.{i}"
            q, k, v = (heads(linear(x, f"{layer}.attention.self.{n}")) for n in ("query", "key", "value"))
            a = mx.fast.scaled_dot_product_attention(q, k, v, scale=32**-0.5, mask=keep)
            a = a.transpose(0, 2, 1, 3).reshape(rows, length, DIMS)
            x = norm(x + linear(a, f"{layer}.attention.output.dense"), f"{layer}.attention.output.LayerNorm")
            h = linear(x, f"{layer}.intermediate.dense")
            h = 0.5 * h * (1 + mx.erf(h / 2**0.5))
            x = norm(x + linear(h, f"{layer}.output.dense"), f"{layer}.output.LayerNorm")
        x = x.astype(mx.float32)
        return (x * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)

    return lambda ids, mask: np.array(bert(mx.array(ids), mx.array(mask)))


def _backend():
    choice = os.environ.get("EMBED_BACKEND")  # "onnx" or "mlx" to force one
    if choice != "onnx":
        try:
            return _mlx()
        except ImportError:
            if choice == "mlx":
                raise
    return _onnx()


def encode(texts: list[str]) -> np.ndarray:
    """Unit-length vectors, one row per text."""
    out = np.empty((len(texts), DIMS), np.float32)
    if not texts:
        return out
    forward = _backend()
    tokens = [e.ids for e in _tokenizer().encode_batch(texts)]
    order = sorted(range(len(texts)), key=lambda i: len(tokens[i]))  # similar lengths together
    for start in range(0, len(order), BATCH):
        batch = order[start : start + BATCH]
        longest = len(tokens[batch[-1]])
        length = min(MAX_TOKENS, -(-longest // 32) * 32)  # few distinct shapes, few recompiles
        ids = np.zeros((len(batch), length), np.int32)
        mask = np.zeros_like(ids)
        for row, i in enumerate(batch):
            ids[row, : len(tokens[i])] = tokens[i]
            mask[row, : len(tokens[i])] = 1
        out[batch] = forward(ids, mask)
    return out / np.linalg.norm(out, axis=1, keepdims=True)


def embed_missing(conn, log=print) -> int:
    """Embed every paper without a vector. Saved in chunks, so it can stop and resume."""
    done, start = 0, time.time()
    while True:
        rows = conn.execute(
            "select p.id, p.title, p.abstract from papers p"
            " where not p.withdrawn and not exists"
            " (select 1 from embeddings e where e.paper_id = p.id) order by p.id limit %s",
            (CHUNK,),
        ).fetchall()
        conn.commit()  # do not hold a transaction open while the model runs
        if not rows:
            return done
        vectors = encode([text_for(t, a) for _, t, a in rows])
        with conn.cursor() as cur:
            cur.executemany(
                "insert into embeddings (paper_id, model, vector) values (%s, %s, %s)"
                " on conflict (paper_id) do nothing",
                [(r[0], MODEL, HalfVector(v)) for r, v in zip(rows, vectors)],
            )
        conn.commit()
        done += len(rows)
        log(f"  embedded {done:,} ({done / (time.time() - start):.0f} per second)")
