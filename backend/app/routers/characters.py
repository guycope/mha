"""MHA RP Chatbot - Characters Router"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
from app.database import get_db
from app.schemas import CharacterCreate, CharacterResponse
from app.models import Character, User
from app.services import character_ai
from sqlalchemy import select
from pydantic import BaseModel
from app.auth import get_current_user, is_admin

router = APIRouter(prefix="/api/characters", tags=["characters"])


class DialogueRequest(BaseModel):
    situation: str
    player_action: str


@router.post("/", response_model=CharacterResponse)
async def create_character(
    character_data: CharacterCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new NPC character. Only admins can create characters."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Only admins can create characters")
    
    character = Character(
        chatbot_id=character_data.chatbot_id,
        name=character_data.name,
        hero_name=character_data.hero_name,
        quirk=character_data.quirk,
        personality=character_data.personality,
        background=character_data.background,
        speech_patterns=character_data.speech_patterns,
        current_state={"location": "unknown", "mood": "neutral"},
    )
    db.add(character)
    await db.commit()
    await db.refresh(character)
    return character


@router.get("/", response_model=List[CharacterResponse])
async def list_characters(
    active_only: bool = True,
    chatbot_id: int = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List characters, optionally filtered by chatbot."""
    query = select(Character)
    if active_only:
        query = query.where(Character.is_active == True)
    if chatbot_id is not None:
        query = query.where(Character.chatbot_id == chatbot_id)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{character_name}", response_model=CharacterResponse)
async def get_character(
    character_name: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a character by name."""
    character = await character_ai.get_character(db, character_name)
    if not character:
        raise HTTPException(status_code=404, detail="Character not found")
    return character


@router.put("/{character_id}", response_model=CharacterResponse)
async def update_character(
    character_id: int,
    character_data: CharacterCreate,
    current_user: User = Depends(get_current_user),
    is_active: bool = None,
    db: AsyncSession = Depends(get_db),
):
    """Update a character. Only admins can update characters."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Only admins can update characters")
    
    result = await db.execute(
        select(Character).where(Character.id == character_id)
    )
    character = result.scalar_one_or_none()
    if not character:
        raise HTTPException(status_code=404, detail="Character not found")
    
    # Update fields
    character.name = character_data.name
    character.hero_name = character_data.hero_name
    character.quirk = character_data.quirk
    character.personality = character_data.personality
    character.background = character_data.background
    character.speech_patterns = character_data.speech_patterns
    if is_active is not None:
        character.is_active = is_active
    
    await db.commit()
    await db.refresh(character)
    return character


@router.post("/{character_name}/dialogue")
async def get_character_dialogue(
    character_name: str,
    request: DialogueRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get dialogue from a specific character."""
    dialogue = await character_ai.generate_dialogue(
        db=db,
        character_name=character_name,
        situation=request.situation,
        player_action=request.player_action,
    )
    return {"character": character_name, "dialogue": dialogue}
