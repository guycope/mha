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

# Determine docker command (use sudo if needed)
DOCKER_CMD="docker"
COMPOSE_CMD="docker compose"
if ! docker info > /dev/null 2>&1; then
    if sudo docker info > /dev/null 2>&1; then
        echo "🔑 Using sudo for Docker access..."
        DOCKER_CMD="sudo docker"
        COMPOSE_CMD="sudo docker compose"
    else
        echo "❌ Docker is not running or not accessible."
        echo ""
        echo "Try one of these:"
        echo "  1. Start the Docker service:  sudo systemctl start docker"
        echo "  2. Add your user to docker group:  sudo usermod -aG docker \$USER"
        echo "     (then log out and back in)"
        exit 1
    fi
fi

echo "🚀 Starting services..."
echo ""

# Start Docker Compose
$COMPOSE_CMD up --build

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
