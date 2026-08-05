# Embedding Configuration

## Current Setup

Your project is configured to use **OpenRouter's free NVIDIA Nemotron 3 Embed 1B** model:

```bash
EMBEDDING_PROVIDER=openrouter
EMBEDDING_MODEL=openrouter/nvidia/nemotron-3-embed-1b:free
```

## Why This is Great

✅ **Completely Free** - No API costs for embeddings
✅ **High Quality** - 1536-dimensional vectors (same as OpenAI)
✅ **Single API Key** - Uses your existing OpenRouter key
✅ **No Extra Setup** - Works out of the box

## How It Works

1. When you send a message, the system generates an embedding using Nemotron 3 Embed 1B
2. The embedding (1536-dimensional vector) is stored in Qdrant
3. When searching memories, your query is embedded and compared to stored vectors
4. Most relevant memories are retrieved and included in the conversation context

## Vector Dimensions

Different embedding models produce different vector sizes:

| Provider | Model | Dimensions | Cost |
|----------|-------|------------|------|
| **OpenRouter** | Nemotron 3 Embed 1B | 1536 | **FREE** |
| OpenAI | text-embedding-3-small | 1536 | $0.02/1M tokens |
| Local | all-MiniLM-L6-v2 | 384 | Free (local) |

**Important**: If you switch embedding providers, you must clear the Qdrant database because vector dimensions are incompatible:

```bash
docker-compose down -v  # Removes all volumes
docker-compose up --build
```

## Switching to Local Embeddings (Optional)

If you want embeddings that work completely offline:

1. Edit `.env`:
   ```bash
   EMBEDDING_PROVIDER=local
   EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
   ```

2. Clear Qdrant:
   ```bash
   docker-compose down -v
   docker-compose up --build
   ```

**Trade-offs:**
- ✅ Works offline
- ✅ No API calls
- ❌ Lower quality (384 vs 1536 dimensions)
- ❌ Requires ~80MB model download

## Switching to OpenAI Embeddings (Optional)

If you want to use OpenAI embeddings:

1. Edit `.env`:
   ```bash
   EMBEDDING_PROVIDER=openai
   EMBEDDING_MODEL=openai/text-embedding-3-small
   OPENAI_API_KEY=sk-...  # Required
   ```

2. Clear Qdrant:
   ```bash
   docker-compose down -v
   docker-compose up --build
   ```

**Trade-offs:**
- ✅ High quality
- ✅ Well-tested
- ❌ Requires OpenAI API key
- ❌ Small cost (~$0.02 per 1M tokens)

## Performance

**Nemotron 3 Embed 1B** provides:
- Fast embedding generation (~100-200ms per text)
- High-quality semantic understanding
- Excellent for conversation memory retrieval
- No rate limits (uses your OpenRouter quota)

## Troubleshooting

### "Embedding error: 401"
- Verify your OpenRouter API key is correct
- Check the key has access to embedding models

### "Embedding error: 404"
- The model might be temporarily unavailable
- Try switching to local or OpenAI embeddings

### Poor memory retrieval
- Increase `memory_top_k` in `backend/app/config.py`
- Lower `memory_relevance_threshold` in config
- Consider switching to OpenAI embeddings for better quality

## Cost Comparison

For a typical RP session with ~100 messages:

| Provider | Cost per Session | Monthly (daily use) |
|----------|------------------|---------------------|
| **OpenRouter (Nemotron)** | **$0.00** | **$0.00** |
| OpenAI | ~$0.002 | ~$0.06 |
| Local | $0.00 | $0.00 |

**Recommendation**: Stick with OpenRouter Nemotron - it's free and high quality!
