"""Tests for bit-packed code storage. Run: python -m pytest tests/"""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from gilial_code.compression.code_store import pack_codes, unpack_codes, save_codes, load_codes  # noqa: E402
from gilial_code.compression.compressor import Compressor  # noqa: E402
from gilial_code.compression.turboquant import TurboQuant  # noqa: E402


@pytest.mark.parametrize("bits", range(2, 9))
def test_pack_roundtrip(bits):
    rng = np.random.default_rng(bits)
    codes = rng.integers(0, 2 ** bits, size=(17, 301), dtype=np.uint8)
    packed = pack_codes(codes, bits)
    assert packed.shape == (17, int(np.ceil(301 * bits / 8)))
    assert np.array_equal(unpack_codes(packed, bits, 301), codes)


@pytest.mark.parametrize("use_qjl", [True, False])
def test_save_load_decodes_identically(tmp_path, use_qjl):
    rng = np.random.default_rng(0)
    x = rng.standard_normal((200, 64)).astype(np.float32)
    tq = TurboQuant(dim=64, bits=4, use_qjl=use_qjl)
    codes, qjl, norms = tq.encode_batch(x)
    ids = [f"vec-{i}" for i in range(200)]

    path = str(tmp_path / "store.npz")
    n_bytes = save_codes(path, ids, codes, qjl, norms, tq)
    assert n_bytes == os.path.getsize(path)

    ids2, tq2, codes2, qjl2, norms2 = load_codes(path)
    assert ids2 == ids
    assert np.array_equal(codes2, codes)
    assert np.array_equal(norms2, norms)
    for i in (0, 99, 199):
        a = tq.decode(codes[i], float(norms[i]), qjl[i] if use_qjl else None)
        b = tq2.decode(codes2[i], float(norms2[i]), qjl2[i] if use_qjl else None)
        assert np.allclose(a, b)


class FakeConnector:
    def __init__(self, n, dim):
        rng = np.random.default_rng(1)
        self.vectors = [{"id": str(i), "values": rng.standard_normal(dim).tolist()} for i in range(n)]
        self.dim = dim
        self.upserts = 0

    def get_index_stats(self):
        return {"total_vector_count": len(self.vectors), "dimension": self.dim}

    def get_all(self, limit):
        return self.vectors[:limit]


def test_store_path_measures_real_size_and_leaves_index_alone(tmp_path):
    conn = FakeConnector(n=2000, dim=768)
    path = str(tmp_path / "idx.npz")
    result = Compressor().compress(conn, strategy="balanced", dry_run=False, store_path=path)

    assert result["measured"] and result["stored_bytes"] == os.path.getsize(path)
    float32_bytes = 2000 * 768 * 4
    ratio = float32_bytes / result["stored_bytes"]
    assert ratio > 6.0  # 4-bit + QJL at 768 dims is ~6.3x after ids/header overhead
    assert not hasattr(conn, "index")  # never touched the Pinecone write path
