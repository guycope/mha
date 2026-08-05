# My Hero Academia RP Chatbot

## Quick Start

1. Copy `.env.example` to `.env` and add your OpenRouter API key
2. Run `./start.sh` or `docker-compose up --build`
3. Open http://localhost:8000

## What You Get

- **Multi-LLM Support**: OpenRouter with Gemma 4 31B (free!)
- **Free Embeddings**: NVIDIA Nemotron 3 Embed 1B via OpenRouter
- **Long-Term Memory**: Qdrant vector DB + PostgreSQL
- **Dynamic World**: Consequences, character reactions, evolving story
- **Player Agency**: Your choices shape the narrative
- **Containerized**: Docker Compose for easy deployment
- **Modern UI**: Tailwind CSS

## Configuration

Your setup uses **completely free** models via OpenRouter:
- LLM: `openrouter/google/gemma-4-31b-it:free`
- Embeddings: `openrouter/nvidia/nemotron-3-embed-1b:free`

Just add your OpenRouter API key to `.env` and you're ready to go!

See README.md for full documentation.
