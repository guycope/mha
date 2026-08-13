"""MHA RP Chatbot - Player Router"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from typing import List
from app.database import get_db
from app.schemas import PlayerCreate, PlayerResponse
from app.models import Player, User
from app.auth import get_current_user, check_tier_limit, is_admin

router = APIRouter(prefix="/api/players", tags=["players"])


@router.post("/", response_model=PlayerResponse)
async def create_player(
    player_data: PlayerCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new player character."""
    # Set user_id from authenticated user if not provided
    user_id = player_data.user_id if player_data.user_id is not None else current_user.id
    
    # Ensure user_id matches current user (or admin can create for anyone)
    if not is_admin(current_user) and user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Cannot create characters for other users")
    
    # Check tier limit
    await check_tier_limit(db, current_user, "character")
    
    # If this is marked as default, unset any existing default for this user+chatbot
    if player_data.is_default:
        await db.execute(
            update(Player)
            .where(Player.user_id == user_id, Player.chatbot_id == player_data.chatbot_id)
            .values(is_default=False)
        )
    
    player = Player(
        user_id=user_id,
        chatbot_id=player_data.chatbot_id,
        name=player_data.name,
        hero_name=player_data.hero_name,
        quirk=player_data.quirk,
        quirk_description=player_data.quirk_description,
        quirk_positives=player_data.quirk_positives,
        quirk_negatives=player_data.quirk_negatives,
        age=player_data.age,
        gender=player_data.gender,
        national_origin=player_data.national_origin,
        appearance=player_data.appearance,
        background=player_data.background,
        is_default=player_data.is_default,
        stats={
            "strength": 5,
            "intelligence": 5,
            "creativity": 5,
            "charisma": 5,
            "endurance": 5,
            "quirk_mastery": 3,
        },
        inventory=[],
        relationships={},
    )
    db.add(player)
    await db.commit()
    await db.refresh(player)
    return player


@router.get("/", response_model=List[PlayerResponse])
async def list_players(
    chatbot_id: int = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List players for the current user (admin can see all)."""
    query = select(Player)
    if not is_admin(current_user):
        query = query.where(Player.user_id == current_user.id)
    if chatbot_id is not None:
        query = query.where(Player.chatbot_id == chatbot_id)
    query = query.order_by(Player.created_at.desc())
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/default", response_model=PlayerResponse)
async def get_default_player(
    chatbot_id: int = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the default player character for the current user."""
    query = select(Player).where(Player.is_default == True, Player.user_id == current_user.id)
    if chatbot_id is not None:
        query = query.where(Player.chatbot_id == chatbot_id)
    result = await db.execute(query)
    player = result.scalar_one_or_none()
    
    # If no default, return the most recently created player for this user
    if not player:
        query = select(Player).where(Player.user_id == current_user.id)
        if chatbot_id is not None:
            query = query.where(Player.chatbot_id == chatbot_id)
        query = query.order_by(Player.created_at.desc()).limit(1)
        result = await db.execute(query)
        player = result.scalar_one_or_none()
    
    if not player:
        raise HTTPException(status_code=404, detail="No players found")
    
    return player


@router.get("/{player_id}", response_model=PlayerResponse)
async def get_player(
    player_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a player by ID."""
    query = select(Player).where(Player.id == player_id)
    if not is_admin(current_user):
        query = query.where(Player.user_id == current_user.id)
    result = await db.execute(query)
    player = result.scalar_one_or_none()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    return player


@router.put("/{player_id}", response_model=PlayerResponse)
async def update_player(
    player_id: int,
    player_data: PlayerCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a player character."""
    query = select(Player).where(Player.id == player_id)
    if not is_admin(current_user):
        query = query.where(Player.user_id == current_user.id)
    result = await db.execute(query)
    player = result.scalar_one_or_none()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    
    # If this is marked as default, unset any existing default for this user+chatbot
    if player_data.is_default:
        await db.execute(
            update(Player)
            .where(Player.user_id == player.user_id, Player.chatbot_id == player.chatbot_id)
            .values(is_default=False)
        )
    
    # Update fields
    player.name = player_data.name
    player.hero_name = player_data.hero_name
    player.quirk = player_data.quirk
    player.quirk_description = player_data.quirk_description
    player.quirk_positives = player_data.quirk_positives
    player.quirk_negatives = player_data.quirk_negatives
    player.age = player_data.age
    player.gender = player_data.gender
    player.national_origin = player_data.national_origin
    player.appearance = player_data.appearance
    player.background = player_data.background
    player.is_default = player_data.is_default
    
    await db.commit()
    await db.refresh(player)
    return player


@router.put("/{player_id}/set-default", response_model=PlayerResponse)
async def set_default_player(
    player_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Set a player as the default character."""
    query = select(Player).where(Player.id == player_id)
    if not is_admin(current_user):
        query = query.where(Player.user_id == current_user.id)
    result = await db.execute(query)
    player = result.scalar_one_or_none()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    
    # Unset defaults for this user+chatbot
    await db.execute(
        update(Player)
        .where(Player.user_id == player.user_id, Player.chatbot_id == player.chatbot_id)
        .values(is_default=False)
    )
    
    player.is_default = True
    await db.commit()
    await db.refresh(player)
    return player


@router.delete("/{player_id}")
async def delete_player(
    player_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a player character."""
    query = select(Player).where(Player.id == player_id)
    if not is_admin(current_user):
        query = query.where(Player.user_id == current_user.id)
    result = await db.execute(query)
    player = result.scalar_one_or_none()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    
    # Delete associated world events first
    from app.models import WorldEvent, Session
    from sqlalchemy import delete
    
    # Get all sessions for this player
    session_result = await db.execute(
        select(Session).where(Session.player_id == player_id)
    )
    sessions = session_result.scalars().all()
    
    # Delete world events for each session
    for session in sessions:
        await db.execute(
            delete(WorldEvent).where(WorldEvent.session_id == session.id)
        )
    
    # Now delete the player (this will cascade to sessions and messages)
    await db.delete(player)
    await db.commit()
    return {"message": "Player deleted"}
