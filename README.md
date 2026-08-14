# My Hero Academia RP Chatbot

An AI-powered roleplaying chatbot set in the My Hero Academia universe with excellent long-term memory, dynamic world state, and player agency.

## Features

- **Multi-LLM Support**: Works with OpenAI, Anthropic, Ollama, Groq, OpenRouter, and more via LiteLLM
- **Dynamic Model Management**: Admins can add, edit, and manage custom OpenRouter models through the web interface
- **Free Embeddings**: NVIDIA Nemotron 3 Embed 1B via OpenRouter (no extra cost!)
- **Long-Term Memory**: Semantic search with Qdrant vector database + structured storage in PostgreSQL
- **Dynamic World**: World state evolves based on player actions and consequences
- **Character AI**: NPCs with distinct personalities, speech patterns, and memory of interactions
- **Player Agency**: Your choices matter - actions have consequences that shape the story
- **Character Selector**: Easily switch between multiple characters with one click
- **Token Tracking**: Monitor LLM usage and costs per user, session, and model
- **Containerized**: Docker Compose setup for easy deployment
- **Modern UI**: Tailwind CSS with responsive design

## Architecture

```
┌─────────────┐
│  Frontend   │  HTML + Tailwind CSS
└──────┬──────┘
       │
┌──────▼──────┐
│   FastAPI   │  Backend API
└──────┬──────┘
       │
       ├─────────────┬──────────────┐
       │             │              │
┌──────▼──────┐ ┌────▼────┐ ┌──────▼──────┐
│  LiteLLM    │ │ Qdrant  │ │ PostgreSQL  │
│ (Multi-LLM) │ │ (Vector)│ │ (Structured)│
└─────────────┘ └─────────┘ └─────────────┘
```

## Quick Start

### Prerequisites

- Docker and Docker Compose
- OpenRouter API key (free tier available at https://openrouter.ai)

### Setup

1. **Clone and configure:**
   ```bash
   cd mha
   cp .env.example .env
   ```

2. **Edit `.env` with your OpenRouter API key:**
   ```bash
   OPEN_ROUTER_API_KEY=sk-or-v1-your-key-here
   ```

3. **Start the services:**
   ```bash
   docker-compose up --build
   ```

4. **Open your browser:**
   ```
   http://localhost:8000
   ```

**That's it!** Both the LLM (Gemma 4 31B) and embeddings (Nemotron 3 Embed 1B) are free via OpenRouter.

## Usage

### Creating Your Hero

1. Enter your hero name, real name, quirk, and background
2. Click "Start Your Adventure!"
3. Begin your roleplaying journey at U.A. High!

### Action Types

- **💬 Speak**: Dialogue with characters
- **🎭 Act**: Physical actions and decisions
- **💭 Think**: Internal thoughts (narrator knows, characters don't)

### Character Selector

The chat interface includes a character selector that makes it easy to manage multiple characters:

- **View All Characters**: See all your created characters in a dropdown
- **Quick Switch**: Change characters with one click (creates a new session)
- **Default Character**: Your default character is marked with a ⭐ star
- **Character Info**: See character name and quirk at a glance
- **Create New**: Quickly create a new character without leaving the chat

To switch characters:
1. Click the character dropdown in the chat interface
2. Select a different character
3. Confirm the switch (this starts a new session)
4. Begin your adventure with the new character!

### Memory System

The chatbot automatically:
- Stores important conversations and events
- Retrieves relevant memories during interactions
- Tracks character relationships and world state
- Maintains continuity across sessions

### Model Management (Admin Only)

Administrators can dynamically manage available LLM models through the web interface:

**Accessing Model Management:**
1. Log in as an admin user
2. Navigate to `/admin`
3. Click "🤖 Manage Models" in the header

**Adding a New Model:**
1. Fill in the model details:
   - **Model ID**: Full OpenRouter identifier (e.g., `openrouter/google/gemini-pro`)
   - **Display Name**: User-friendly name shown in the UI
   - **Provider**: Model provider (e.g., Google, OpenAI, Anthropic)
   - **Description**: Optional description of the model's capabilities
   - **Free Model**: Check if this is a free-tier model
2. Click "Add Model"
3. The model immediately appears in the chat model selector for all users

**Managing Existing Models:**
- **Enable/Disable**: Toggle models active without deleting them
- **Edit**: Update model details anytime
- **Delete**: Remove models completely

**Benefits:**
- No code changes required to add new models
- Instant availability across all chat sessions
- Centralized model management
- Track which models are free vs. paid

## Configuration

### LLM Models

Edit `.env` to change models:

```bash
# OpenAI
LITELLM_MODEL=openai/gpt-4o
LITELLM_MODEL=openai/gpt-3.5-turbo

# Anthropic
LITELLM_MODEL=anthropic/claude-sonnet-4-20250514

# Ollama (local)
LITELLM_MODEL=ollama/llama3

# Groq
LITELLM_MODEL=groq/llama-3.1-70b-versatile
```

### Embedding Models

For memory search (all options):

```bash
# OpenRouter (FREE - recommended)
EMBEDDING_PROVIDER=openrouter
EMBEDDING_MODEL=openrouter/nvidia/nemotron-3-embed-1b:free

# OpenAI
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=openai/text-embedding-3-small

# Local (no API needed)
EMBEDDING_PROVIDER=local
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
```

## API Endpoints

### Players
- `POST /api/players/` - Create a new player
- `GET /api/players/` - List all players
- `GET /api/players/{id}` - Get player details

### Sessions
- `POST /api/chat/session` - Create a new RP session
- `GET /api/chat/session/{id}` - Get session details
- `POST /api/chat/session/{id}/message` - Send a message
- `GET /api/chat/session/{id}/messages` - Get message history

### Characters
- `POST /api/characters/` - Create a new NPC
- `GET /api/characters/` - List characters
- `GET /api/characters/{name}` - Get character details
- `POST /api/characters/{name}/dialogue` - Get character dialogue

### Memory
- `POST /api/chat/session/{id}/memory/search?query=...` - Search memories

### Models (Admin Only)
- `GET /api/models/` - List all available models (hardcoded + custom)
- `GET /api/models/custom` - List custom models only
- `POST /api/models/custom` - Create a new custom model
- `PUT /api/models/custom/{id}` - Update a custom model
- `DELETE /api/models/custom/{id}` - Delete a custom model

## Development

### Local Development (without Docker)

1. **Install PostgreSQL and Qdrant**

2. **Install Python dependencies:**
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

3. **Run the backend:**
   ```bash
   uvicorn app.main:app --reload
   ```

4. **Serve the frontend:**
   ```bash
   # The frontend is served by FastAPI at /
   # Or use any static file server
   ```

### Project Structure

```
mha/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app
│   │   ├── config.py            # Configuration
│   │   ├── database.py          # Database setup
│   │   ├── models.py            # SQLAlchemy models
│   │   ├── schemas.py           # Pydantic schemas
│   │   ├── routers/             # API routes
│   │   │   ├── chat.py
│   │   │   ├── players.py
│   │   │   └── characters.py
│   │   └── services/            # Business logic
│   │       ├── llm_service.py
│   │       ├── memory_service.py
│   │       ├── world_engine.py
│   │       ├── character_ai.py
│   │       └── seed_data.py
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   └── index.html               # Tailwind UI
├── docker-compose.yml
├── .env.example
└── README.md
```

## Features in Detail

### Long-Term Memory

- **Semantic Search**: Qdrant stores conversation embeddings for contextual retrieval
- **Structured Storage**: PostgreSQL tracks players, sessions, characters, and events
- **Automatic Flagging**: LLM analyzes messages for importance and stores memorable ones
- **Context-Aware**: Retrieves relevant memories during conversations

### Dynamic World

- **World State**: Tracks time, weather, location, story arc, tension level
- **Consequences**: Player actions trigger world changes
- **Character Reactions**: NPCs respond to events based on personality
- **Quest Tracking**: Active and completed quests stored per session

### Character AI

- **Personality Profiles**: Each character has distinct traits and speech patterns
- **Memory**: Characters remember interactions with the player
- **Relationships**: Affinity scores change based on interactions
- **Dynamic Behavior**: Characters react to world events

### Player Agency

- **Multiple Action Types**: Speak, act, or think
- **Meaningful Choices**: Actions have real consequences
- **Branching Narratives**: Story adapts to player decisions
- **Character Development**: Stats and relationships evolve

## Troubleshooting

### Qdrant Connection Error
```bash
# Check if Qdrant is running
docker-compose ps qdrant

# Restart Qdrant
docker-compose restart qdrant
```

### Database Connection Error
```bash
# Check PostgreSQL
docker-compose ps postgres

# View logs
docker-compose logs postgres
```

### LLM API Errors
- Verify API keys in `.env`
- Check model name format (e.g., `openai/gpt-4o`, `openrouter/google/gemma-4-31b-it:free`)
- Ensure you have API credits/quota
- For OpenRouter, check https://openrouter.ai/credits

## Roadmap

- [ ] Character relationship visualization
- [ ] Quest system with objectives
- [ ] Combat system with dice rolls
- [ ] Multiple save slots
- [ ] Export/import save games
- [ ] Custom character creation for NPCs
- [ ] Voice synthesis for character dialogue
- [ ] Image generation for scenes

## License

MIT

## Credits

Built with:
- FastAPI
- LiteLLM
- Qdrant
- PostgreSQL
- Tailwind CSS
- My Hero Academia (© Kōhei Horikoshi)

---

**Plus Ultra!** 🦸‍♂️🦸‍♀️
