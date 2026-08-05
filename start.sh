#!/bin/bash

echo "🦸 My Hero Academia RP Chatbot - Quick Start"
echo "============================================"
echo ""
echo "Configuration:"
echo "  - LLM: Gemma 4 31B (via OpenRouter - FREE)"
echo "  - Embeddings: Nemotron 3 Embed 1B (via OpenRouter - FREE)"
echo ""

# Check if .env exists
if [ ! -f .env ]; then
    echo "📝 Creating .env from .env.example..."
    cp .env.example .env
    echo ""
    echo "⚠️  IMPORTANT: Edit .env and add your OpenRouter API key!"
    echo "   Get a free key at: https://openrouter.ai"
    echo "   Example: OPEN_ROUTER_API_KEY=sk-or-v1-your-key"
    echo ""
    read -p "Press Enter after you've configured .env..."
fi

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker is not running. Please start Docker and try again."
    exit 1
fi

echo "🚀 Starting services..."
echo ""

# Start Docker Compose
docker-compose up --build

echo ""
echo "✅ Services are running!"
echo ""
echo "🌐 Open your browser to: http://localhost:8000"
echo ""
echo "📊 Service URLs:"
echo "   - Frontend: http://localhost:8000"
echo "   - API Docs: http://localhost:8000/docs"
echo "   - Qdrant:   http://localhost:6333"
echo ""
echo "Press Ctrl+C to stop all services"
