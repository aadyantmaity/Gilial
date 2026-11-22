"""Recall@10 benchmark for Gilial's TurboQuant on real GloVe-300 embeddings.

Download the vectors (about 376 MB) from the gensim-data release:
  https://github.com/RaRe-Technologies/gensim-data/releases/download/glove-wiki-gigaword-300/glove-wiki-gigaword-300.gz

Usage (from the repo root):
  python benchmarks/recall_glove.py path/to/glove-wiki-gigaword-300.gz
"""
import gzip
import sys
import time

import numpy as np

import os

glove_path = sys.argv[1]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gilial_code.compression.turboquant import TurboQuant  # noqa: E402

N_DB = 100_000      # database vectors (most frequent words)
N_Q = 1_000         # held-out query vectors (next most frequent words)
K = 10
rng = np.random.default_rng(0)


def load(path, n):
    vecs = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        f.readline()  # header
        for line in f:
            parts = line.rstrip().split(" ")
            if len(parts) != 301:
                continue
            vecs.append(np.asarray(parts[1:], dtype=np.float32))
            if len(vecs) >= n:
                break
    return np.stack(vecs)


t0 = time.time()
X = load(glove_path, N_DB + N_Q)
X /= np.linalg.norm(X, axis=1, keepdims=True)  # cosine similarity
db, q = X[:N_DB], X[N_DB:N_DB + N_Q]
print(f"Loaded {X.shape} in {time.time()-t0:.1f}s")


def topk(db_mat, queries, k):
    scores = queries @ db_mat.T
    idx = np.argpartition(-scores, k, axis=1)[:, :k]
    return idx


truth = topk(db, q, K)


def decode_batch(tq, codes, packed, norms):
    """Vectorised copy of TurboQuant.decode (same math as Gilial's decode)."""
    recon = tq.recon_levels[codes]
    if tq.use_qjl and packed is not None:
        bits = np.unpackbits(packed, axis=1)[:, : tq.qjl_bits].astype(np.float32) * 2 - 1
        recon = recon + (bits @ tq.P) * np.sqrt(2 / np.pi) / tq.qjl_bits
    return (recon @ tq.R) * norms[:, None]


def recall(pred):
    return np.mean([len(set(a) & set(b)) / K for a, b in zip(pred, truth)])


print(f"\n{'bits':>4} {'qjl':>5} {'ratio':>7} {'recall@10':>10}")
rows = []
for bits in (2, 4, 6, 8):
    for use_qjl in (True, False):
        tq = TurboQuant(dim=db.shape[1], bits=bits, seed=42, use_qjl=use_qjl)
        codes, packed, norms = tq.encode_batch(db)
        dec = decode_batch(tq, codes, packed, np.asarray(norms))
        # sanity check: vectorised decode matches Gilial's single-vector decode
        ref = tq.decode(codes[0], float(norms[0]), packed[0] if packed is not None else None)
        assert np.allclose(ref, dec[0], atol=1e-4)
        r = recall(topk(dec, q, K))  # full-precision queries vs. quantized database
        ratio = tq.bytes_per_vector_original() / tq.bytes_per_vector_quantized()
        rows.append((bits, use_qjl, ratio, r))
        print(f"{bits:>4} {str(use_qjl):>5} {ratio:>6.2f}x {r*100:>9.1f}%")

for use_qjl in (False, True):
    tq768 = TurboQuant(dim=768, bits=4, seed=42, use_qjl=use_qjl)
    print(f"768-dim, 4-bit, qjl={use_qjl}: {tq768.bytes_per_vector_original()/tq768.bytes_per_vector_quantized():.2f}x")
