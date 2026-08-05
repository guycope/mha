# OpenRouter Setup Guide

## Configuration

Your `.env` is configured to use **OpenRouter** with:
- **LLM**: Gemma 4 31B (`openrouter/google/gemma-4-31b-it:free`)
- **Embeddings**: NVIDIA Nemotron 3 Embed 1B (`openrouter/nvidia/nemotron-3-embed-1b:free`)

Both are **completely free** and use your single OpenRouter API key!

```bash
LITELLM_MODEL=openrouter/google/gemma-4-31b-it:free
EMBEDDING_PROVIDER=openrouter
EMBEDDING_MODEL=openrouter/nvidia/nemotron-3-embed-1b:free
OPEN_ROUTER_API_KEY=sk-or-v1-...
```

## Embedding Options

Your setup uses **OpenRouter's free NVIDIA Nemotron 3 Embed 1B** model:

```bash
EMBEDDING_PROVIDER=openrouter
EMBEDDING_MODEL=openrouter/nvidia/nemotron-3-embed-1b:free
```

**Pros:**
- ✅ Completely free
- ✅ High quality (1536 dimensions, same as OpenAI)
- ✅ No additional API keys needed
- ✅ Uses your existing OpenRouter key

**Alternative Options:**

### Option 1: Local Embeddings

```bash
EMBEDDING_PROVIDER=local
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
```

**Pros:**
- No API calls at all
- Works offline
- Fast for small batches

**Cons:**
- Lower quality (384 dimensions)
- Requires downloading model (~80MB)

### Option 2: OpenAI Embeddings

```bash
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=openai/text-embedding-3-small
OPENAI_API_KEY=sk-...  # Required
```

**Pros:**
- High quality (1536 dimensions)
- Well-tested

**Cons:**
- Requires OpenAI API key
- Small cost per embedding (~$0.02 per 1M tokens)

## Switching Embedding Providers

1. Edit `.env`:
   ```bash
   EMBEDDING_PROVIDER=local  # or openai, or openrouter
   ```

2. Update the model if needed:
   ```bash
   # For OpenRouter (free)
   EMBEDDING_MODEL=openrouter/nvidia/nemotron-3-embed-1b:free
   
   # For OpenAI
   EMBEDDING_MODEL=openai/text-embedding-3-small
   OPENAI_API_KEY=sk-...  # Required
   
   # For local
   EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
   ```

3. **Important**: If you switch providers, you need to clear the Qdrant collection:
   ```bash
   docker-compose down -v  # Removes volumes
   docker-compose up --build
   ```

   This is because different embedding models produce incompatible vector dimensions.

## Available OpenRouter Models

You can change `LITELLM_MODEL` to any OpenRouter model:

```bash
# Google
LITELLM_MODEL=openrouter/google/gemma-4-31b-it
LITELLM_MODEL=openrouter/google/gemini-pro-1.5

# Meta
LITELLM_MODEL=openrouter/meta-llama/llama-3.1-70b-instruct

# Anthropic (via OpenRouter)
LITELLM_MODEL=openrouter/anthropic/claude-3.5-sonnet

# Mistral
LITELLM_MODEL=openrouter/mistralai/mistral-large
```

See https://openrouter.ai/models for the full list.

## Testing Your Setup

1. Start the services:
   ```bash
   ./start.sh
   ```

2. Check the API is running:
   ```bash
   curl http://localhost:8000/health
   ```

3. Open http://localhost:8000 and create your hero!

## Troubleshooting

### "OpenRouter API error"
- Verify your API key in `.env`
- Check you have credits at https://openrouter.ai/credits

### "Embedding error"
- Verify your OpenRouter API key is set
- Check you have access to the Nemotron model at https://openrouter.ai/models
- If using local embeddings, ensure `sentence-transformers` is installed
- If using OpenAI embeddings, verify your API key

### "Qdrant collection error"
- If you switched embedding providers, clear the volumes:
  ```bash
  docker-compose down -v
  docker-compose up --build
  ```

## Performance Tips

- **Gemma 4 31B** is a good balance of quality and speed
- For faster responses, try smaller models like `openrouter/google/gemma-4-12b-it`
- For higher quality, try `openrouter/anthropic/claude-3.5-sonnet`
- **Nemotron 3 Embed 1B** provides excellent quality embeddings for free
- If you notice poor memory retrieval, try increasing `memory_top_k` in config

## Cost Estimation

**OpenRouter (Gemma 4 31B):**
- Input: ~$0.0003 per 1K tokens
- Output: ~$0.0003 per 1K tokens
- Typical RP session: ~$0.01-0.05 per hour

**OpenRouter Embeddings (Nemotron 3 Embed 1B):**
- ✅ **FREE** - No cost!
- 1536-dimensional vectors
- High quality

**Local Embeddings (if switched):**
- Free (runs on your machine)
- 384-dimensional vectors

**OpenAI Embeddings (if switched):**
- ~$0.02 per 1M tokens
- Typical usage: ~$0.001 per session
