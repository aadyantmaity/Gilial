"""Persist TurboQuant codes at their real, bit-packed size.

Pinecone stores every vector as float32, so writing decoded vectors back to an
index does not make it any smaller. This module saves the compressed
representation itself (bit-packed codes + packed QJL bits + norms) to a local
``.npz`` file or a Google Cloud Storage object, so the storage saving is real
and measurable.

Usage::

    store = save_codes("vectors.gilial.npz", ids, codes, qjl, norms, tq)
    ids, tq, codes, qjl, norms = load_codes("vectors.gilial.npz")
    vec = tq.decode(codes[0], float(norms[0]), qjl[0] if qjl is not None else None)
"""

from __future__ import annotations

import io
import json
import os
from typing import List, Optional, Tuple

import numpy as np

from gilial_code.compression.turboquant import TurboQuant

FORMAT_VERSION = 1


# ----------------------------------------------------------------------
# Bit packing: uint8 codes in [0, 2**bits) -> `bits` bits per code
# ----------------------------------------------------------------------

def pack_codes(codes: np.ndarray, bits: int) -> np.ndarray:
    """Pack (n, dim) uint8 codes into (n, ceil(dim * bits / 8)) bytes."""
    codes = np.asarray(codes, dtype=np.uint8)
    n, dim = codes.shape
    # (n, dim, 8) little-endian bits; keep only the low `bits` bits of each code
    unpacked = np.unpackbits(codes[:, :, None], axis=2, bitorder="little")[:, :, :bits]
    return np.packbits(unpacked.reshape(n, dim * bits), axis=1)


def unpack_codes(packed: np.ndarray, bits: int, dim: int) -> np.ndarray:
    """Inverse of :func:`pack_codes`."""
    packed = np.asarray(packed, dtype=np.uint8)
    n = packed.shape[0]
    flat = np.unpackbits(packed, axis=1)[:, : dim * bits].reshape(n, dim, bits)
    full = np.zeros((n, dim, 8), dtype=np.uint8)
    full[:, :, :bits] = flat
    return np.packbits(full, axis=2, bitorder="little").reshape(n, dim)


# ----------------------------------------------------------------------
# Save / load
# ----------------------------------------------------------------------

def _params(tq: TurboQuant) -> dict:
    return {
        "format_version": FORMAT_VERSION,
        "dim": tq.dim,
        "bits": tq.bits,
        "seed": tq.seed,
        "use_qjl": tq.use_qjl,
        "qjl_bits": tq.qjl_bits,
        "clip_sigmas": tq.clip_sigmas,
    }


def save_codes(
    path: str,
    ids: List[str],
    codes: np.ndarray,
    qjl: Optional[np.ndarray],
    norms: np.ndarray,
    tq: TurboQuant,
) -> int:
    """Save compressed vectors to ``path`` (local file or ``gs://bucket/object``).

    Returns the number of bytes written, i.e. the real compressed size.
    """
    arrays = {
        "params": np.frombuffer(json.dumps(_params(tq)).encode(), dtype=np.uint8),
        "ids": np.frombuffer(json.dumps(list(ids)).encode(), dtype=np.uint8),
        "codes": pack_codes(codes, tq.bits),
        "norms": np.asarray(norms, dtype=np.float32),
    }
    if qjl is not None:
        arrays["qjl"] = np.asarray(qjl, dtype=np.uint8)

    buf = io.BytesIO()
    np.savez(buf, **arrays)  # uncompressed: size reflects the encoding itself
    data = buf.getvalue()

    if path.startswith("gs://"):
        _gcs_blob(path).upload_from_string(data, content_type="application/octet-stream")
    else:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    return len(data)


def load_codes(
    path: str,
) -> Tuple[List[str], TurboQuant, np.ndarray, Optional[np.ndarray], np.ndarray]:
    """Load vectors saved by :func:`save_codes`.

    Returns ``(ids, tq, codes, qjl, norms)`` where ``tq`` is a TurboQuant
    rebuilt with the same seed, so ``tq.decode`` reproduces the vectors.
    """
    if path.startswith("gs://"):
        raw = io.BytesIO(_gcs_blob(path).download_as_bytes())
    else:
        raw = path
    with np.load(raw) as z:
        params = json.loads(z["params"].tobytes().decode())
        if params.get("format_version") != FORMAT_VERSION:
            raise ValueError(f"Unsupported Gilial store version: {params.get('format_version')}")
        ids = json.loads(z["ids"].tobytes().decode())
        tq = TurboQuant(
            dim=params["dim"],
            bits=params["bits"],
            seed=params["seed"],
            use_qjl=params["use_qjl"],
            qjl_bits=params["qjl_bits"],
            clip_sigmas=params["clip_sigmas"],
        )
        codes = unpack_codes(z["codes"], tq.bits, tq.dim)
        qjl = z["qjl"] if "qjl" in z.files else None
        norms = z["norms"]
    return ids, tq, codes, qjl, norms


def _gcs_blob(uri: str):
    try:
        from google.cloud import storage  # optional dependency
    except ImportError as e:  # pragma: no cover
        raise ImportError(
            "Saving to gs:// paths needs google-cloud-storage: pip install google-cloud-storage"
        ) from e
    bucket, _, name = uri[len("gs://"):].partition("/")
    if not bucket or not name:
        raise ValueError(f"Expected gs://bucket/object, got {uri!r}")
    return storage.Client().bucket(bucket).blob(name)
