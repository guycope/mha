"""MHA RP Chatbot - World Engine Service"""
from typing import Dict, Any, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import Session, Character, WorldEvent, Scenario, Prompt, GlobalSettings
from app.services.llm_service import llm_service
from app.services.memory_service import memory_service
from app.services.character_database import get_character_pool
from app.services.seed_data import MHA_PROMPTS, GLOBAL_DEFAULTS
import json
import random


class WorldEngine:
    """Manages dynamic world state, consequences, and narrative progression."""

    def __init__(self):
        self.default_world_state = {
            "time_of_day": "morning",
            "weather": "clear",
            "current_arc": "introduction",
            "tension_level": 0.3,
            "active_threats": [],
            "public_sentiment": "neutral",
        }

    async def get_world_context(
        self,
        db: AsyncSession,
        session_id: int,
    ) -> Dict[str, Any]:
        """Get current world state and context for the session."""
        # Get session
        result = await db.execute(
            select(Session).where(Session.id == session_id)
        )
        session = result.scalar_one_or_none()

        if not session:
            return {"world_state": self.default_world_state}

        # Get the player character
        from app.models import Player
        player_result = await db.execute(
            select(Player).where(Player.id == session.player_id)
        )
        player = player_result.scalar_one_or_none()

        # Get scenario for this chatbot
        from app.models import Scenario
        scenario_result = await db.execute(
            select(Scenario)
            .where(Scenario.chatbot_id == session.chatbot_id)
            .order_by(Scenario.is_default.desc(), Scenario.created_at.desc())
            .limit(1)
        )
        scenario = scenario_result.scalar_one_or_none()

        # Get active characters from database, scoped to this chatbot
        char_query = select(Character).where(Character.is_active == True)
        if session.chatbot_id:
            char_query = char_query.where(Character.chatbot_id == session.chatbot_id)
        char_result = await db.execute(char_query)
        characters = char_result.scalars().all()

        # Get recent events
        event_result = await db.execute(
            select(WorldEvent)
            .where(WorldEvent.session_id == session_id)
            .order_by(WorldEvent.created_at.desc())
            .limit(5)
        )
        recent_events = event_result.scalars().all()

        return {
            "world_state": session.world_state or self.default_world_state,
            "current_location": session.current_location or (scenario.location if scenario else None),
            "current_arc": session.current_arc,
            "active_quests": session.active_quests or [],
            "player": {
                "name": player.name,
                "hero_name": player.hero_name,
                "quirk": player.quirk,
                "quirk_description": player.quirk_description,
                "quirk_positives": player.quirk_positives,
                "quirk_negatives": player.quirk_negatives,
                "age": player.age,
                "gender": player.gender,
                "national_origin": player.national_origin,
                "appearance": player.appearance,
                "background": player.background,
            } if player else None,
            "scenario": {
                "name": scenario.name,
                "introduction": scenario.introduction,
                "location": scenario.location,
                "description": scenario.description,
            } if scenario else None,
            "characters": [
                {
                    "name": c.name,
                    "hero_name": c.hero_name,
                    "quirk": c.quirk,
                    "current_state": c.current_state,
                }
                for c in characters
            ],
            "recent_events": [
                {
                    "title": e.title,
                    "description": e.description,
                    "consequences": e.consequences,
                }
                for e in recent_events
            ],
        }

    async def process_player_action(
        self,
        db: AsyncSession,
        session_id: int,
        player_action: str,
        action_type: str = "speak",
        model: Optional[str] = None,
        nudge: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Process a player action and generate world response."""
        # Get current context (also fetches session)
        context = await self.get_world_context(db, session_id)

        # Get session for chatbot_id and in_universe_time
        result = await db.execute(
            select(Session).where(Session.id == session_id)
        )
        session = result.scalar_one_or_none()
        chatbot_id = session.chatbot_id if session else None
        in_universe_time = session.in_universe_time if session else None

        # Get character memories for characters present in scene - increase limits
        characters_present = [c["name"] for c in context.get("characters", [])[:10]]
        character_memories = await memory_service.get_character_memories(
            db, session_id, characters_present, limit_per_character=10  # Increased from 5 to 10
        )
        global_facts = await memory_service.get_global_facts(db, session_id, limit=20)  # Increased from 10 to 20

        # Add time and memory info to context
        context["in_universe_time"] = in_universe_time
        context["character_memories"] = character_memories
        context["global_facts"] = global_facts
        context["characters_present"] = characters_present
        context["difficulty_level"] = session.difficulty_level if session else 5  # Add difficulty level

        # Get relevant memories - increase limit for better context
        memories = await memory_service.search_memories(
            query=player_action,
            session_id=session_id,
            limit=10,  # Increased from 3 to 10 for better context
        )

        # Get recent messages - increase limit for better context
        recent_messages = await memory_service.get_recent_messages(
            db, session_id, limit=20  # Increased from 10 to 20 for better context
        )

        # For long sessions, add a conversation summary
        conversation_summary = ""
        if len(recent_messages) >= 20:
            conversation_summary = await memory_service.get_conversation_summary(
                db, session_id, max_messages=50
            )

        # Build system prompt (loads from DB per chatbot)
        system_prompt = await self._build_narrator_prompt(db, chatbot_id, context)

        # Load all chatbot-specific prompts from DB
        chatbot_prompts = await self._load_chatbot_prompts(db, chatbot_id)

        # If there's a nudge, append it to the player action for context
        effective_action = player_action
        if nudge:
            effective_action = f"{player_action}\n\n[Player clarification: {nudge}]"

        # Generate narration with optional model override
        response = await llm_service.generate_narration(
            system_prompt=system_prompt,
            player_action=effective_action,
            context={
                "world_state": context["world_state"],
                "recent_messages": recent_messages,
                "conversation_summary": conversation_summary,  # Add summary for long sessions
                "difficulty_level": context["difficulty_level"],  # Pass difficulty level
            },
            memories=memories,
            model=model,
            action_type=action_type,
            chatbot_prompts=chatbot_prompts,
            db=db,
            user_id=session.user_id if session else None,
            session_id=session_id,
            chatbot_id=chatbot_id,
        )

        # Extract memories from the exchange (character observations + global facts)
        extraction = await memory_service.extract_memories(
            db=db,
            session_id=session_id,
            player_action=player_action,
            narrator_response=response,
            characters_present=characters_present,
            in_universe_time=in_universe_time or "Unknown",
            model=model,
        )

        # Store character memories
        if extraction.get("character_observations"):
            await memory_service.store_character_memories(
                db, session_id, extraction["character_observations"],
                in_universe_time or "Unknown"
            )

        # Store global facts
        if extraction.get("global_facts"):
            await memory_service.store_global_facts(
                db, session_id, extraction["global_facts"],
                in_universe_time or "Unknown"
            )

        # Handle time advancement (only if player explicitly advances time)
        time_advanced = False
        if extraction.get("time_advance") and extraction["time_advance"].lower() != "null":
            new_time = memory_service.advance_in_universe_time(
                in_universe_time, extraction["time_advance"]
            )
            if session:
                session.in_universe_time = new_time
                await db.commit()
            in_universe_time = new_time
            time_advanced = True

        # Examine and Think don't change the world state
        if action_type in ("examine", "think"):
            return {
                "response": response,
                "world_state_update": None,
                "memory_stored": False,
                "in_universe_time": in_universe_time,
                "time_advanced": time_advanced,
            }

        # Analyze consequences (only for act and speak)
        consequences = await llm_service.generate_consequences(
            player_action=player_action,
            world_state=context["world_state"],
            character_states=context["characters"],
            model=model,
            action_type=action_type,
        )

        # Check if this should be stored in memory
        is_memorable = await llm_service.analyze_memory_worthiness(
            player_action, context, model=model, action_type=action_type
        )

        if is_memorable:
            await memory_service.store_memory(
                session_id=session_id,
                text=f"Player {action_type}: {player_action}",
                memory_type="conversation",
                metadata={"action_type": action_type},
            )

        # Store significant events
        if consequences.get("new_events"):
            for event_desc in consequences["new_events"][:2]:
                await memory_service.store_world_event(
                    db=db,
                    session_id=session_id,
                    event_type="consequence",
                    title="World Event",
                    description=event_desc,
                    consequences=consequences,
                    importance=0.8,
                )

        # Update session world state
        await self._update_world_state(db, session_id, consequences)

        return {
            "response": response,
            "world_state_update": consequences.get("world_changes"),
            "memory_stored": is_memorable,
            "in_universe_time": in_universe_time,
            "time_advanced": time_advanced,
        }

    async def _load_chatbot_prompts(
        self,
        db: AsyncSession,
        chatbot_id: Optional[int],
    ) -> Dict[str, str]:
        """Load all chatbot-specific prompts from DB."""
        if not chatbot_id:
            return MHA_PROMPTS.copy()
        
        result = await db.execute(
            select(Prompt).where(Prompt.chatbot_id == chatbot_id)
        )
        prompts = result.scalars().all()
        if prompts:
            return {p.name: p.content for p in prompts}
        return MHA_PROMPTS.copy()

    async def _build_narrator_prompt(
        self,
        db: AsyncSession,
        chatbot_id: Optional[int],
        context: Dict[str, Any],
    ) -> str:
        """Build the system prompt combining global settings + chatbot-specific prompts."""
        # Load global settings
        result = await db.execute(select(GlobalSettings).limit(1))
        global_settings = result.scalar_one_or_none()

        general_prompt = GLOBAL_DEFAULTS["general_prompt"]
        content_guidelines = GLOBAL_DEFAULTS["content_guidelines_sfw"]
        if global_settings:
            if global_settings.general_prompt:
                general_prompt = global_settings.general_prompt
            if global_settings.content_mode == "nsfw" and global_settings.content_guidelines_nsfw:
                content_guidelines = global_settings.content_guidelines_nsfw
            elif global_settings.content_guidelines_sfw:
                content_guidelines = global_settings.content_guidelines_sfw

        # Load the chatbot-specific narrator prompt from DB
        narrator_prompt_text = MHA_PROMPTS.get("narrator", "")
        if chatbot_id:
            result = await db.execute(
                select(Prompt).where(
                    Prompt.chatbot_id == chatbot_id,
                    Prompt.name == "narrator",
                )
            )
            prompt_row = result.scalar_one_or_none()
            if prompt_row:
                narrator_prompt_text = prompt_row.content

        # Also load the chatbot's system_prompt for extra flavor
        chatbot_system = ""
        if chatbot_id:
            from app.models import Chatbot
            result = await db.execute(
                select(Chatbot).where(Chatbot.id == chatbot_id)
            )
            chatbot = result.scalar_one_or_none()
            if chatbot and chatbot.system_prompt:
                chatbot_system = chatbot.system_prompt

        # Build the final prompt: global -> chatbot system -> chatbot narrator -> content guidelines
        prompt = general_prompt + "\n\n"
        if chatbot_system:
            prompt += chatbot_system + "\n\n"
        prompt += narrator_prompt_text
        prompt += "\n\n" + content_guidelines
        prompt += "\n\nCurrent context:"

        # In-universe time
        if context.get("in_universe_time"):
            try:
                from datetime import datetime
                dt = datetime.fromisoformat(context["in_universe_time"])
                time_str = dt.strftime("%A, %B %d, %Y at %I:%M %p")
            except (ValueError, TypeError):
                time_str = context["in_universe_time"]
            prompt += f"\nIn-universe time: {time_str}"

        if context.get("current_location"):
            prompt += f"\nLocation: {context['current_location']}"
        if context.get("current_arc"):
            prompt += f"\nStory arc: {context['current_arc']}"

        # Player character info
        if context.get("player"):
            p = context["player"]
            prompt += "\n\nPlayer Character:"
            if p.get("hero_name"):
                prompt += f"\n  Hero Name: {p['hero_name']}"
            if p.get("name"):
                prompt += f"\n  Real Name: {p['name']}"
            if p.get("age"):
                prompt += f"\n  Age: {p['age']}"
            if p.get("gender"):
                prompt += f"\n  Gender: {p['gender']}"
            if p.get("national_origin"):
                prompt += f"\n  Origin: {p['national_origin']}"
            if p.get("appearance"):
                prompt += f"\n  Appearance: {p['appearance']}"
            if p.get("quirk"):
                prompt += f"\n  Quirk: {p['quirk']}"
            if p.get("quirk_description"):
                prompt += f"\n  Quirk Details: {p['quirk_description']}"
            if p.get("quirk_positives"):
                prompt += f"\n  Quirk Strengths: {p['quirk_positives']}"
            if p.get("quirk_negatives"):
                prompt += f"\n  Quirk Weaknesses: {p['quirk_negatives']}"
            if p.get("background"):
                prompt += f"\n  Background: {p['background']}"

        # Scenario info
        if context.get("scenario"):
            s = context["scenario"]
            prompt += "\n\nCurrent Scenario:"
            if s.get("name"):
                prompt += f"\n  Name: {s['name']}"
            if s.get("description"):
                prompt += f"\n  Description: {s['description']}"
            if s.get("location"):
                prompt += f"\n  Location: {s['location']}"
            if s.get("introduction"):
                prompt += f"\n  Introduction: {s['introduction']}"

        if context.get("characters"):
            prompt += "\n\nCharacters present in scene:"
            for char in context["characters"]:
                prompt += f"\n- {char['name']}"
                if char.get("hero_name"):
                    prompt += f" ({char['hero_name']})"
                if char.get("quirk"):
                    prompt += f" - Quirk: {char['quirk']}"

        # Character memories (only for present characters)
        if context.get("character_memories"):
            prompt += "\n\nCharacter memories (what each character knows/has observed):"
            for char_name, mems in context["character_memories"].items():
                if mems:
                    prompt += f"\n  {char_name} remembers:"
                    for mem in mems[-5:]:  # Last 5 memories
                        prompt += f"\n    - {mem['content']}"

        # Global facts
        if context.get("global_facts"):
            prompt += "\n\nEstablished facts:"
            for fact in context["global_facts"][-10:]:
                prompt += f"\n- {fact['content']}"

        if context.get("recent_events"):
            prompt += "\n\nRecent events:"
            for event in context["recent_events"][:3]:
                prompt += f"\n- {event['title']}: {event['description']}"

        prompt += "\n\nRespond as the narrator, describing what happens next. Be vivid and engaging."

        return prompt

    async def _update_world_state(
        self,
        db: AsyncSession,
        session_id: int,
        consequences: Dict[str, Any],
    ):
        """Update the session's world state based on consequences."""
        result = await db.execute(
            select(Session).where(Session.id == session_id)
        )
        session = result.scalar_one_or_none()

        if not session:
            return

        # Merge world changes
        if consequences.get("world_changes"):
            current_state = session.world_state or self.default_world_state.copy()
            current_state.update(consequences["world_changes"])
            session.world_state = current_state

        # Update character relationships
        if consequences.get("relationship_changes"):
            # This would update character states in the database
            pass

        await db.commit()


world_engine = WorldEngine()
