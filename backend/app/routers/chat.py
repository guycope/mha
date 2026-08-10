"""MHA RP Chatbot - Chat Router"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from app.database import get_db
from app.schemas import ChatRequest, ChatResponse, MessageResponse, SessionCreate, SessionResponse, TimeAdvanceRequest
from app.models import Session, Message, Player, CharacterMemory, User, Scenario
from app.services import world_engine, memory_service, llm_service
from app.auth import get_current_user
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
    # Ensure user_id matches current user
    if current_user.role != "admin" and session_data.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Cannot create sessions for other users")
    
    # Verify player exists and belongs to user
    result = await db.execute(
        select(Player).where(Player.id == session_data.player_id, Player.user_id == current_user.id)
    )
    player = result.scalar_one_or_none()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    
    # Check if a session already exists for this combo
    existing_query = select(Session).where(
        Session.user_id == current_user.id,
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
        user_id=current_user.id,
        chatbot_id=session_data.chatbot_id,
        player_id=session_data.player_id,
        scenario_id=session_data.scenario_id,
        title=session_data.title or (scenario.name if scenario else "New Adventure"),
        current_location=scenario.location if scenario else None,
        world_state=world_state,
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
    """List all sessions for the current user."""
    query = select(Session).where(Session.user_id == current_user.id)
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
    if current_user.role != "admin":
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.post("/session/{session_id}/message", response_model=ChatResponse)
async def send_message(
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
    if current_user.role != "admin":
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
    if current_user.role != "admin":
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
async def send_message_stream(
    session_id: int,
    chat_request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Send a message and get streaming response."""
    # Verify session exists and belongs to user
    query = select(Session).where(Session.id == session_id)
    if current_user.role != "admin":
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
    if current_user.role != "admin":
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
    if current_user.role != "admin":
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
    if current_user.role != "admin":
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
    """Reset a session: delete all messages but keep metadata."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if current_user.role != "admin":
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Delete all messages
    await db.execute(
        sql_delete(Message).where(Message.session_id == session_id)
    )

    # Reset world state to defaults
    session.world_state = {
        "time_of_day": "morning",
        "weather": "clear",
        "current_arc": "introduction",
        "tension_level": 0.3,
        "active_threats": [],
        "public_sentiment": "neutral",
    }
    await db.commit()

    # Get scenario introduction if available
    intro_message = "Your adventure begins anew..."
    result = await db.execute(
        select(Scenario)
        .where(Scenario.chatbot_id == session.chatbot_id)
        .order_by(Scenario.is_default.desc(), Scenario.created_at.desc())
        .limit(1)
    )
    scenario = result.scalar_one_or_none()
    if scenario and scenario.introduction:
        intro_message = scenario.introduction
        if scenario.location:
            session.current_location = scenario.location

    await db.commit()

    return {
        "detail": "Session reset",
        "introduction": intro_message,
        "world_state_update": {
            "location": session.current_location,
            "arc": "Introduction",
        },
    }


@router.post("/session/{session_id}/time/advance")
async def advance_time(
    session_id: int,
    request: TimeAdvanceRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Manually advance the in-universe time."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if current_user.role != "admin":
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    new_time = memory_service.advance_in_universe_time(
        session.in_universe_time, request.amount
    )
    session.in_universe_time = new_time
    await db.commit()

    return {
        "in_universe_time": new_time,
        "advanced_by": request.amount,
    }


@router.get("/session/{session_id}/memories/characters")
async def get_character_memories(
    session_id: int,
    character_names: str = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get per-character memories. Pass character_names as comma-separated list."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if current_user.role != "admin":
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Session not found")

    if not character_names:
        result = await db.execute(
            select(CharacterMemory.character_name)
            .where(CharacterMemory.session_id == session_id)
            .distinct()
        )
        names = [row[0] for row in result.all()]
    else:
        names = [n.strip() for n in character_names.split(",")]

    memories = await memory_service.get_character_memories(
        db, session_id, names, limit_per_character=20
    )
    return {"character_memories": memories}


@router.get("/session/{session_id}/memories/global")
async def get_global_facts(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get global facts for a session."""
    # Verify session belongs to user
    query = select(Session).where(Session.id == session_id)
    if current_user.role != "admin":
        query = query.where(Session.user_id == current_user.id)
    result = await db.execute(query)
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Session not found")

    facts = await memory_service.get_global_facts(db, session_id, limit=50)
    return {"global_facts": facts}
