"""MHA RP Chatbot - Chat Router"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from app.database import get_db
from app.schemas import ChatRequest, ChatResponse, MessageResponse, SessionCreate, SessionResponse, TimeAdvanceRequest
from app.models import Session, Message, Player, CharacterMemory
from app.services import world_engine, memory_service, llm_service
from sqlalchemy import select
import json

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/session", response_model=SessionResponse)
async def create_session(
    session_data: SessionCreate,
    scenario_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    """Create a new RP session for a player."""
    # Verify player exists
    result = await db.execute(
        select(Player).where(Player.id == session_data.player_id)
    )
    player = result.scalar_one_or_none()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    
    # Get scenario if provided, otherwise get default
    from app.models import Scenario
    scenario = None
    if scenario_id:
        result = await db.execute(
            select(Scenario).where(Scenario.id == scenario_id)
        )
        scenario = result.scalar_one_or_none()
    else:
        # Get default scenario
        result = await db.execute(
            select(Scenario).where(Scenario.is_default == True)
        )
        scenario = result.scalar_one_or_none()
        if not scenario:
            # Get most recent scenario
            result = await db.execute(
                select(Scenario).order_by(Scenario.created_at.desc()).limit(1)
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
        chatbot_id=session_data.chatbot_id,
        player_id=session_data.player_id,
        title=session_data.title or (scenario.name if scenario else "New Adventure"),
        current_location=scenario.location if scenario else None,
        world_state=world_state,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


@router.get("/session/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get session details."""
    result = await db.execute(
        select(Session).where(Session.id == session_id)
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.post("/session/{session_id}/message", response_model=ChatResponse)
async def send_message(
    session_id: int,
    chat_request: ChatRequest,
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
    db: AsyncSession = Depends(get_db),
):
    """Get message history for a session."""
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
):
    """Search long-term memories for the session."""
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
    db: AsyncSession = Depends(get_db),
):
    """Send a message and get streaming response."""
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
    db: AsyncSession = Depends(get_db),
):
    """Delete a message and all subsequent messages in the session."""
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
    db: AsyncSession = Depends(get_db),
):
    """Re-submit a player message to get a different narrator response.
    Optionally include a nudge (clarification) in the body."""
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
    db: AsyncSession = Depends(get_db),
):
    """Edit a player message and re-submit it. Deletes subsequent messages and generates new response."""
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
