# Difficulty Slider Feature

## Overview
Added a difficulty slider to the chat interface that allows players to adjust the GM's hostility/challenge level from 1 (Very Easy) to 10 (Nightmare). This gives players control over how challenging they want their adventure to be.

## Features

### 1. Database Changes
- Added `difficulty_level` column to the `sessions` table (INTEGER, default: 5)
- Range: 1-10 scale
- Default: 5 (Normal difficulty)

### 2. Backend Changes

#### Models (`backend/app/models.py`)
- Added `difficulty_level` field to Session model

#### Schemas (`backend/app/schemas.py`)
- Added `difficulty_level` to SessionCreate and SessionResponse schemas
- Validation: must be between 1 and 10

#### API Endpoints (`backend/app/routers/chat.py`)
- New endpoint: `PUT /api/chat/session/{session_id}/difficulty`
- Updates the difficulty level for a session
- Validates that the level is between 1 and 10
- Returns the updated difficulty level

#### World Engine (`backend/app/services/world_engine.py`)
- Passes `difficulty_level` from session to LLM context
- Includes difficulty level in the context sent to narration generation

#### LLM Service (`backend/app/services/llm_service.py`)
- Added difficulty level instructions to the system prompt
- Different instructions for each difficulty level (1-10)
- Applied to both regular and streaming narration methods

### 3. Frontend Changes

#### Chat Interface (`frontend/chat.html`)
- Added difficulty slider in the world state section
- Slider range: 1-10
- Visual labels: "Very Easy", "Normal", "Nightmare"
- Real-time label updates showing current difficulty level
- Slider initializes when:
  - Creating a new session
  - Resuming an existing session

#### JavaScript Functions
- `updateDifficulty(level)`: Sends PUT request to update difficulty
- `updateDifficultyLabel(level)`: Updates the UI label and slider position
- Difficulty labels:
  1. Very Easy (1/10)
  2. Easy (2/10)
  3. Below Normal (3/10)
  4. Slightly Easy (4/10)
  5. Normal (5/10)
  6. Slightly Hard (6/10)
  7. Hard (7/10)
  8. Very Hard (8/10)
  9. Extreme (9/10)
  10. Nightmare (10/10)

## How It Works

### For Players
1. The difficulty slider appears in the world state section of the chat interface
2. Players can drag the slider to adjust difficulty from 1 to 10
3. The label updates in real-time to show the current difficulty level
4. Changes take effect immediately for the next narration

### For the AI/GM
The difficulty level is injected into the system prompt with specific instructions:

**Low Difficulty (1-4):**
- World is forgiving
- Challenges are minimal/manageable
- Enemies are weaker
- Success is more likely
- Focus on exploration and story

**Normal Difficulty (5):**
- Balanced challenges
- Fair obstacles
- No advantage or disadvantage
- Success requires skill and strategy

**High Difficulty (6-10):**
- World is challenging/hostile
- Enemies are stronger
- Mistakes have serious consequences
- Success requires excellent strategy
- At level 10: "relentlessly hostile", "overwhelming challenges", "survival is uncertain"

## Database Migration

The column was added via SQL:
```sql
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS difficulty_level INTEGER DEFAULT 5;
```

## Testing

To test the feature:
1. Start a new chat session
2. Locate the difficulty slider in the world state section
3. Adjust the slider to different levels
4. Send a message and observe how the GM's tone and challenge level changes
5. The slider should persist when resuming a session

## Future Enhancements

Potential improvements:
- Visual indicators (color changes) based on difficulty level
- Difficulty presets (Easy, Normal, Hard, Nightmare)
- Per-chatbot default difficulty settings
- Difficulty-based token limits (harder challenges = longer responses)
- Achievement system for completing challenges at higher difficulties
