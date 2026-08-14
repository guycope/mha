"""MHA RP Chatbot - Chat Router"""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from datetime import datetime
from app.database import get_db
from app.schemas import ChatRequest, ChatResponse, MessageResponse, SessionCreate, SessionResponse, TimeAdvanceRequest
from app.models import Session, Message, Player, CharacterMemory, User, Scenario, GlobalFact
from app.services import world_engine, memory_service, llm_service
from app.auth import get_current_user, is_admin
from app.rate_limiter import limiter, CHAT_RATE_LIMIT
from sqlalchemy import select, delete as sql_delete
import json

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/session", response_model=SessionResponse)
async def create_session(
    session_data: SessionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new RP session for a player. Enforces one session per (user, chatbot, character, scenario) combo."""
    # Set user_id from authenticated user if not provided
    user_id = session_data.user_id if session_data.user_id is not None else current_user.id
    
    # Ensure user_id matches current user (admins can create for any user)
    if not is_admin(current_user) and user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Cannot create sessions for other users")
    
    # Verify player exists and belongs to user (admins bypass ownership check)
    player_owner_id = user_id if is_admin(current_user) else current_user.id
    result = await db.execute(
        select(Player).where(Player.id == session_data.player_id, Player.user_id == player_owner_id)
    )
    player = result.scalar_one_or_none()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    
    # Check if a session already exists for this combo
    existing_query = select(Session).where(
        Session.user_id == user_id,
        Session.chatbot_id == session_data.chatbot_id,
        Session.player_id == session_data.player_id,
    )
    if session_data.scenario_id:
        existing_query = existing_query.where(Session.scenario_id == session_data.scenario_id)
    else:
        existing_query = existing_query.where(Session.scenario_id.is_(None))
    
    result = await db.execute(existing_query)
    existing = result.scalar_one_or_none()
    if existing:
        return existing  # Return existing session instead of creating duplicate
    
    # Get scenario if provided
    scenario = None
    if session_data.scenario_id:
        result = await db.execute(
            select(Scenario).where(Scenario.id == session_data.scenario_id)
        )
        scenario = result.scalar_one_or_none()
    
    # Build initial world state
    world_state = {
        "time_of_day": "morning",
        "weather": "clear",
        "current_arc": "introduction",
        "tension_level": 0.3,
        "active_threats": [],
        "public_sentiment": "neutral",
    }
    
    if scenario and scenario.initial_state:
        world_state.update(scenario.initial_state)
    
    session = Session(
        user_id=user_id,
        chatbot_id=session_data.chatbot_id,
        player_id=session_data.player_id,
        scenario_id=session_data.scenario_id,
        title=session_data.title or (scenario.name if scenario else "New Adventure"),
        current_location=scenario.location if scenario else None,
        world_state=world_state,
        in_universe_time=datetime.utcnow().isoformat(),
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


@router.get("/sessions", response_model=List[SessionResponse])
async def list_sessions(
    chatbot_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all sessions for the current user (admins can see all)."""
    query = select(Session)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    if chatbot_id is not None:
        query = query.where(Session.chatbot_id == chatbot_id)
    query = query.order_by(Session.updated_at.desc())
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/session/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get session details."""
    query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.put("/session/{session_id}/difficulty")
async def update_session_difficulty(
    session_id: int,
    difficulty_level: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update the difficulty level for a session (1-10 scale)."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Validate difficulty level
    if difficulty_level < 1 or difficulty_level > 10:
        raise HTTPException(status_code=400, detail="Difficulty level must be between 1 and 10")
    
    session.difficulty_level = difficulty_level
    await db.commit()
    await db.refresh(session)
    
    return {"detail": "Difficulty level updated", "difficulty_level": difficulty_level}


@router.post("/session/{session_id}/message", response_model=ChatResponse)
@limiter.limit(CHAT_RATE_LIMIT)
async def send_message(
    request: Request,
    session_id: int,
    chat_request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Send a message and get the world's response."""
    # Verify session exists
    result = await db.execute(
        select(Session).where(Session.id == session_id)
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Store player message
    player_message = Message(
        session_id=session_id,
        role="player",
        content=chat_request.message,
    )
    db.add(player_message)
    await db.commit()

    # Process through world engine with optional model override
    result = await world_engine.process_player_action(
        db=db,
        session_id=session_id,
        player_action=chat_request.message,
        action_type=chat_request.action_type,
        model=chat_request.model,
    )

    # Store narrator response
    narrator_message = Message(
        session_id=session_id,
        role="narrator",
        content=result["response"],
        is_memorable=result["memory_stored"],
    )
    db.add(narrator_message)
    await db.commit()

    return ChatResponse(
        response=result["response"],
        role="narrator",
        world_state_update=result.get("world_state_update"),
        memory_stored=result["memory_stored"],
    )


@router.get("/session/{session_id}/messages", response_model=List[MessageResponse])
async def get_messages(
    session_id: int,
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get message history for a session."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Session not found")
    
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.created_at.asc())
        .limit(limit)
    )
    return result.scalars().all()


@router.post("/session/{session_id}/memory/search")
async def search_memories(
    session_id: int,
    query: str,
    limit: int = 5,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Search long-term memories for the session."""
    # Verify session belongs to user
    sess_query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        sess_query = sess_query.where(Session.user_id == current_user.id)
    result = await db.execute(sess_query)
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Session not found")
    
    memories = await memory_service.search_memories(
        query=query,
        session_id=session_id,
        limit=limit,
    )
    return {"memories": memories}


@router.post("/session/{session_id}/message/stream")
@limiter.limit(CHAT_RATE_LIMIT)
async def send_message_stream(
    request: Request,
    session_id: int,
    chat_request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Send a message and get streaming response."""
    # Verify session exists and belongs to user
    query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Store player message
    player_message = Message(
        session_id=session_id,
        role="player",
        content=chat_request.message,
    )
    db.add(player_message)
    await db.commit()

    async def generate():
        """Generate streaming response."""
        try:
            # Get context and memories
            context = await world_engine.get_world_context(db, session_id)
            memories = await memory_service.search_memories(
                query=chat_request.message,
                session_id=session_id,
                limit=3,
            )
            recent_messages = await memory_service.get_recent_messages(
                db, session_id, limit=10
            )

            # Build system prompt
            system_prompt = await world_engine._build_narrator_prompt(db, session.chatbot_id, context)

            # Load chatbot-specific prompts
            chatbot_prompts = await world_engine._load_chatbot_prompts(db, session.chatbot_id)

            # Stream the narration
            full_response = ""
            async for chunk in llm_service.generate_narration_stream(
                system_prompt=system_prompt,
                player_action=chat_request.message,
                context={
                    "world_state": context["world_state"],
                    "recent_messages": recent_messages,
                },
                memories=memories,
                model=chat_request.model,
                action_type=chat_request.action_type,
                chatbot_prompts=chatbot_prompts,
            ):
                full_response += chunk
                yield json.dumps({"type": "chunk", "content": chunk}) + "\n"

            # Store narrator response
            narrator_message = Message(
                session_id=session_id,
                role="narrator",
                content=full_response,
                is_memorable=False,
            )
            db.add(narrator_message)
            await db.commit()

            # Extract memories and handle time (non-blocking, best-effort)
            in_universe_time = session.in_universe_time
            time_advanced = False
            try:
                characters_present = [c.get("name", "") for c in context.get("characters", [])[:10]]
                extraction = await memory_service.extract_memories(
                    db=db,
                    session_id=session_id,
                    player_action=chat_request.message,
                    narrator_response=full_response,
                    characters_present=characters_present,
                    in_universe_time=in_universe_time or "Unknown",
                    model=chat_request.model,
                )
                if extraction.get("character_observations"):
                    await memory_service.store_character_memories(
                        db, session_id, extraction["character_observations"],
                        in_universe_time or "Unknown"
                    )
                if extraction.get("global_facts"):
                    await memory_service.store_global_facts(
                        db, session_id, extraction["global_facts"],
                        in_universe_time or "Unknown"
                    )
                if extraction.get("time_advance") and extraction["time_advance"].lower() != "null":
                    new_time = memory_service.advance_in_universe_time(
                        in_universe_time, extraction["time_advance"]
                    )
                    session.in_universe_time = new_time
                    await db.commit()
                    in_universe_time = new_time
                    time_advanced = True
            except Exception as e:
                print(f"Memory extraction error (non-fatal): {e}")

            # Send completion signal with message IDs and time info
            yield json.dumps({
                "type": "done",
                "full_response": full_response,
                "player_message_id": player_message.id,
                "narrator_message_id": narrator_message.id,
                "in_universe_time": in_universe_time,
                "time_advanced": time_advanced,
            }) + "\n"

        except Exception as e:
            yield json.dumps({"type": "error", "error": str(e)}) + "\n"

    return StreamingResponse(
        generate(),
        media_type="application/x-ndjson"
    )


@router.delete("/session/{session_id}/messages/{message_id}")
async def delete_message(
    session_id: int,
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a message and all subsequent messages in the session."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Verify message belongs to session
    result = await db.execute(
        select(Message).where(Message.id == message_id, Message.session_id == session_id)
    )
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Delete this message and all messages after it (by created_at)
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session_id, Message.created_at >= message.created_at)
        .order_by(Message.created_at.asc())
    )
    messages_to_delete = result.scalars().all()
    for msg in messages_to_delete:
        await db.delete(msg)
    await db.commit()
    return {"detail": f"Deleted {len(messages_to_delete)} message(s)"}


@router.post("/session/{session_id}/messages/{message_id}/resubmit")
async def resubmit_message(
    session_id: int,
    message_id: int,
    body: Optional[ChatRequest] = None,
    model: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Re-submit a player message to get a different narrator response.
    Optionally include a nudge (clarification) in the body."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Session not found")
    
    nudge = body.nudge if body else None
    use_model = (body.model if body else None) or model
    # Get the player message
    result = await db.execute(
        select(Message).where(Message.id == message_id, Message.session_id == session_id)
    )
    message = result.scalar_one_or_none()
    if not message or message.role != "player":
        raise HTTPException(status_code=404, detail="Player message not found")

    # Delete all messages after this player message
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session_id, Message.created_at > message.created_at)
        .order_by(Message.created_at.asc())
    )
    subsequent = result.scalars().all()
    for msg in subsequent:
        await db.delete(msg)
    await db.commit()

    # Re-process through world engine
    result = await world_engine.process_player_action(
        db=db,
        session_id=session_id,
        player_action=message.content,
        action_type="speak",
        model=use_model,
        nudge=nudge,
    )

    narrator_message = Message(
        session_id=session_id,
        role="narrator",
        content=result["response"],
        is_memorable=result["memory_stored"],
    )
    db.add(narrator_message)
    await db.commit()

    return ChatResponse(
        response=result["response"],
        role="narrator",
        world_state_update=result.get("world_state_update"),
        memory_stored=result["memory_stored"],
    )


@router.put("/session/{session_id}/messages/{message_id}")
async def edit_and_resubmit_message(
    session_id: int,
    message_id: int,
    chat_request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Edit a player message and re-submit it. Deletes subsequent messages and generates new response."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Get the player message
    result = await db.execute(
        select(Message).where(Message.id == message_id, Message.session_id == session_id)
    )
    message = result.scalar_one_or_none()
    if not message or message.role != "player":
        raise HTTPException(status_code=404, detail="Player message not found")

    # Delete all messages after this player message
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session_id, Message.created_at > message.created_at)
        .order_by(Message.created_at.asc())
    )
    subsequent = result.scalars().all()
    for msg in subsequent:
        await db.delete(msg)
    await db.commit()

    # Update the message content
    message.content = chat_request.message
    await db.commit()

    # Process through world engine
    result = await world_engine.process_player_action(
        db=db,
        session_id=session_id,
        player_action=chat_request.message,
        action_type=chat_request.action_type,
        model=chat_request.model,
    )

    narrator_message = Message(
        session_id=session_id,
        role="narrator",
        content=result["response"],
        is_memorable=result["memory_stored"],
    )
    db.add(narrator_message)
    await db.commit()

    return ChatResponse(
        response=result["response"],
        role="narrator",
        world_state_update=result.get("world_state_update"),
        memory_stored=result["memory_stored"],
    )


@router.post("/session/{session_id}/reset")
async def reset_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Reset a session by deleting it entirely. Frontend will handle returning to adventure selection."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Delete global facts for this session first (no cascade defined)
    await db.execute(
        sql_delete(GlobalFact).where(GlobalFact.session_id == session_id)
    )
    
    # Delete the entire session (cascades to messages and memories)
    await db.delete(session)
    await db.commit()
    
    return {"detail": "Session deleted. Start a new adventure!"}


@router.get("/session/{session_id}/memories/characters")
async def get_character_memories(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get character memories for a session."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Get all character memories for this session
    result = await db.execute(
        select(CharacterMemory)
        .where(CharacterMemory.session_id == session_id)
        .order_by(CharacterMemory.created_at.desc())
    )
    memories = result.scalars().all()
    
    # Group by character name
    char_memories = {}
    for mem in memories:
        if mem.character_name not in char_memories:
            char_memories[mem.character_name] = []
        char_memories[mem.character_name].append({
            "content": mem.content,
            "importance": mem.importance,
            "in_universe_time": mem.in_universe_time,
            "memory_type": mem.memory_type,
            "created_at": mem.created_at.isoformat() if mem.created_at else None
        })
    
    return char_memories


@router.get("/session/{session_id}/memories/global")
async def get_global_memories(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get global facts/memories for a session."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Get all global facts for this session
    result = await db.execute(
        select(GlobalFact)
        .where(GlobalFact.session_id == session_id)
        .order_by(GlobalFact.created_at.desc())
    )
    facts = result.scalars().all()
    
    return {
        "global_facts": [
            {
                "content": fact.content,
                "importance": fact.importance,
                "in_universe_time": fact.in_universe_time,
                "created_at": fact.created_at.isoformat() if fact.created_at else None
            }
            for fact in facts
        ]
    }
