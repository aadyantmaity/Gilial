---
title: Compression Strategies
description: Learn about Balanced, Aggressive, High-Quality and custom strategies
---

Gilial compresses vectors using **TurboQuant** — a random-rotation scalar quantisation algorithm. Instead of deleting vectors, it reduces each vector's storage footprint by lowering the number of bits used per dimension. All vectors are retained; only their precision changes.

## Named Strategies

### Balanced (default)

4 bits per dimension with QJL residual correction, ~6.35× compression. The safe production default.

```python
result = client.compress(strategy="balanced", dry_run=False)
```

| Property | Value |
|----------|-------|
| Bits/dim | 4 |
| Compression ratio | ~6.35× (768 dims) |
| Measured recall@10 | 92.0% (see Benchmarks) |
| Use case | Production, safety-first |

### Aggressive

2 bits per dimension with QJL residual correction, ~10.5× compression. Maximum savings.

```python
result = client.compress(strategy="aggressive", dry_run=False)
```

| Property | Value |
|----------|-------|
| Bits/dim | 2 |
| Compression ratio | ~10.5× (768 dims) |
| Measured recall@10 | 69.5% (see Benchmarks) |
| Use case | Cost optimisation, non-critical indexes |

Always validate recall when using Aggressive on production:

```python
result = client.compress(
    strategy="aggressive",
    dry_run=False,
    validate_recall=True,
    recall_n_queries=200,
)
print(result.recall)
```

### High Quality

6 bits per dimension, no QJL stage, ~5.3× compression. Highest recall.

```python
result = client.compress(strategy="high_quality", dry_run=False)
```

| Property | Value |
|----------|-------|
| Bits/dim | 6 |
| Compression ratio | ~5.3× (768 dims) |
| Measured recall@10 | 96.2% (see Benchmarks) |
| Use case | Sensitive indexes, fine-tuned models |

---

## Custom Bit Depth

Override the strategy default with `bits_per_dim` (2–8). Useful when you want something between two named strategies.

```python
# Between balanced (4) and high_quality (6)
result = client.compress(bits_per_dim=5, dry_run=False)

# Or combine with a named strategy as a starting point
result = client.compress(strategy="aggressive", bits_per_dim=3, dry_run=False)
```

---

## How TurboQuant Works

1. **Random rotation** — vectors are multiplied by a seeded random orthogonal matrix, spreading energy evenly across dimensions
2. **Scalar quantisation** — each rotated dimension is quantised to N bits
3. **Optional QJL correction** — a 1-bit residual stage (enabled by default on Balanced and High Quality) improves reconstruction accuracy
4. **Decode to float32** — vectors are decoded back before upserting so the index stays compatible with existing query infrastructure

The precision loss from quantisation is the compression mechanism. No vectors are deleted.

**Where the storage saving happens.** Pinecone stores vectors as float32, so the default write-back keeps the index query-compatible but does not shrink it. Pass `store_path` (a local path or `gs://bucket/object`) to save the bit-packed codes instead; `compressed_size_mb` is then the measured size of that file (~6.2× smaller than float32 at 768 dims with Balanced).

---

## Choosing a Strategy

```
Need maximum savings and can tolerate minor quality loss?
  → aggressive (2-bit)

Running production queries where quality matters most?
  → high_quality (6-bit)

Everything else?
  → balanced (4-bit)  ← start here

Want fine-grained control?
  → bits_per_dim=N
```

Always use `validate_recall=True` before committing to aggressive quantisation on a production index.

---

## Benchmarks

Recall@10 measured with `benchmarks/recall_glove.py`: 100,000 GloVe-300 word vectors (Wikipedia + Gigaword) as the index, 1,000 held-out query vectors, cosine similarity, full-precision queries against the quantized index. Compression ratios in this table are for 300 dimensions; the strategy tables above give ratios at 768 dimensions.

| Bits/dim | QJL | Ratio (300 dims) | Recall@10 |
|----------|-----|------------------|-----------|
| 2 | on | 10.3× | 69.5% |
| 2 | off | 15.2× | 67.2% |
| 4 | on | 6.25× | 92.0% |
| 4 | off | 7.8× | 89.8% |
| 6 | on | 4.5× | 95.7% |
| 6 | off | 5.2× | 96.2% |
| 8 | on | 3.5× | 94.9% |
| 8 | off | 3.95× | 97.4% |

Recall depends on your embeddings, so run recall validation on your own index before applying compression.
