# Gilial

Gilial is a vector compression system for Pinecone indexes. It implements Google Research's [TurboQuant](https://arxiv.org/abs/2504.19874) (random rotation + N-bit scalar quantization + optional 1-bit QJL residual) to shrink every vector's storage footprint while keeping search quality measurable. No vectors are deleted.

## Quick Start

1. **Setup**: Configure your Pinecone API key and index name in your terminal
2. **Run Compression**: Execute the compression algorithm with your preferred strategy (Balanced, Aggressive or High Quality)
3. **Monitor**: Track compression impact through generated metrics and visualizations

## Documentation & Demo

- **[Landing Page](https://gilial-landing.vercel.app/)** - Project overview and features
- **[Documentation](https://gilial-docs.vercel.app/)** - Complete guides, API reference, and best practices

## Key Documents

- **[Strategies & benchmarks](docs/src/content/docs/guides/strategies.md)** - TurboQuant strategies and recall@10 benchmark results
- **[ANALYSIS.md](ANALYSIS.md)** - Results from the earlier deletion-based prototype (kept for history)
- **[backend/API_DOCUMENTATION.md](backend/API_DOCUMENTATION.md)** - API endpoints and client usage
- **[gilial_code/compression/](gilial_code/compression/)** - Compression algorithm implementations

## Features

- **TurboQuant Quantization**: 2–8 bits per dimension, data-oblivious (no codebook training)
- **Multiple Strategies**: Balanced (4-bit), Aggressive (2-bit), High Quality (6-bit), or a custom bit depth
- **Real Storage Savings**: Save bit-packed codes to a local file or `gs://` bucket with `store_path` and get the measured compressed size
- **Recall Validation**: Measure recall@k before and after compression
- **Dry-Run Mode**: Preview compression impact before applying changes
- **Performance Metrics**: Detailed analysis of vector reduction and storage savings

## Architecture

```
gilial_code/
├── api/          # HTTP API client for compression
├── compression/  # Compression algorithms and strategies
└── connectors/   # Pinecone integration

backend/         # API server and main entry point
benchmarks/      # Recall@10 benchmark on GloVe-300
tests/           # Unit tests (python -m pytest tests/)
testing/         # Scripts from the earlier deletion-based prototype
```

## Getting Started

See the [strategies guide](docs/src/content/docs/guides/strategies.md) for benchmark setup and results, or [backend/API_DOCUMENTATION.md](backend/API_DOCUMENTATION.md) for API usage details.

## Benchmarks

On 100K GloVe-300 embeddings (1,000 held-out queries), the default 4-bit + QJL setting keeps **92.0% recall@10** at **6.25x** smaller encoding. The QJL residual raises recall at ≤4 bits but lowers it at ≥6 bits. Full table in the [strategies guide](docs/src/content/docs/guides/strategies.md); run `benchmarks/recall_glove.py` to reproduce.

## Where the savings live

Pinecone stores every vector as float32. By default Gilial decodes quantized vectors back to float32 and upserts them, which keeps your index query-compatible but **does not shrink the Pinecone index**. To get the real saving, pass `store_path` and Gilial saves the bit-packed codes instead (the index is left untouched):

```python
result = client.compress(strategy="balanced", dry_run=False, store_path="gs://my-bucket/index.gilial.npz")
print(result.compressed_size_mb)  # measured size of the saved file
```

At 768 dims the saved file is measured at ~6.2x smaller than float32 (4-bit + QJL, including ids). Load it back with `gilial_code.compression.code_store.load_codes`.
