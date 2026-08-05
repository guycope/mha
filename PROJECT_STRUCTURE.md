# Project Structure

```
mha/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                 # FastAPI application entry point
│   │   ├── config.py               # Configuration management
│   │   ├── database.py             # PostgreSQL connection & session management
│   │   ├── models.py               # SQLAlchemy ORM models
│   │   ├── schemas.py              # Pydantic request/response schemas
│   │   │
│   │   ├── routers/                # API endpoints
│   │   │   ├── __init__.py
│   │   │   ├── chat.py             # Chat session & message endpoints
│   │   │   ├── players.py          # Player character management
│   │   │   └── characters.py       # NPC character management
│   │   │
│   │   └── services/               # Business logic
│   │       ├── __init__.py
│   │       ├── llm_service.py      # Multi-LLM integration (LiteLLM)
│   │       ├── memory_service.py   # Long-term memory (Qdrant + PostgreSQL)
│   │       ├── world_engine.py     # Dynamic world state & consequences
│   │       ├── character_ai.py     # Character personality & dialogue
│   │       └── seed_data.py        # Initial MHA character data
│   │
│   ├── Dockerfile
│   └── requirements.txt
│
├── frontend/
│   └── index.html                  # Tailwind CSS UI
│
├── docker-compose.yml              # Container orchestration
├── .env.example                    # Environment template
├── .gitignore
├── README.md                       # Full documentation
├── QUICKSTART.md                   # Quick start guide
└── start.sh                        # Launch script
```

## Key Components

### Backend Services

1. **LLM Service** (`llm_service.py`)
   - Multi-provider support via LiteLLM
   - Chat completions, embeddings, memory analysis
   - Configurable temperature and response formats

2. **Memory Service** (`memory_service.py`)
   - Qdrant for semantic vector search
   - PostgreSQL for structured data
   - Automatic memory importance detection
   - Context-aware retrieval

3. **World Engine** (`world_engine.py`)
   - Dynamic world state management
   - Consequence generation from player actions
   - Story arc progression
   - Event tracking and importance scoring

4. **Character AI** (`character_ai.py`)
   - Personality-driven dialogue generation
   - Character memory and relationship tracking
   - Dynamic reactions to world events
   - Speech pattern consistency

### Database Models

- **Player**: Hero stats, inventory, relationships
- **Session**: World state, active quests, story arc
- **Message**: Conversation history with memory flags
- **Character**: NPC personalities, quirks, current state
- **WorldEvent**: Consequences and story milestones

### API Endpoints

**Players**
- `POST /api/players/` - Create hero
- `GET /api/players/{id}` - Get hero details

**Sessions**
- `POST /api/chat/session` - Start adventure
- `POST /api/chat/session/{id}/message` - Send action
- `GET /api/chat/session/{id}/messages` - History

**Characters**
- `GET /api/characters/` - List NPCs
- `POST /api/characters/{name}/dialogue` - Talk to NPC

**Memory**
- `POST /api/chat/session/{id}/memory/search` - Search memories

## Data Flow

```
User Action
    ↓
FastAPI Router
    ↓
World Engine (process action)
    ↓
├─→ LLM Service (generate narration)
├─→ Memory Service (retrieve relevant memories)
├─→ Character AI (NPC reactions)
    ↓
Consequence Analysis
    ↓
Update World State
    ↓
Store in Memory (if important)
    ↓
Return Response to User
```

## Memory Architecture

### Short-Term Memory
- Recent messages (last 10) in conversation context
- Current world state
- Active character states

### Long-Term Memory
- **Qdrant**: Semantic search for relevant past events
- **PostgreSQL**: Structured storage of players, sessions, events
- **Automatic Flagging**: LLM determines memory importance
- **Contextual Retrieval**: Memories ranked by relevance score

## Character System

### Pre-seeded Characters
- Izuku Midoriya (Deku)
- Katsuki Bakugo (Dynamight)
- Ochaco Uraraka (Uravity)
- Shoto Todoroki (Shoto)
- All Might
- Tomura Shigaraki

### Character Features
- Personality profiles
- Speech patterns
- Relationship tracking
- Memory of interactions
- Dynamic state updates

## World State

### Tracked Elements
- Time of day
- Weather
- Current location
- Story arc
- Tension level
- Active threats
- Public sentiment
- Active quests

### Consequence System
- World changes from player actions
- Character relationship updates
- New events triggered
- Story progression
