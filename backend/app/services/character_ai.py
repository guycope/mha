"""MHA RP Chatbot - Character AI Service"""
from typing import Dict, Any, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import Character
from app.services.llm_service import llm_service
from app.services.memory_service import memory_service


class CharacterAI:
    """Manages character personalities, dialogue, and dynamic behavior."""

    async def get_character(
        self,
        db: AsyncSession,
        character_name: str,
    ) -> Optional[Character]:
        """Get a character by name."""
        result = await db.execute(
            select(Character).where(Character.name == character_name)
        )
        return result.scalar_one_or_none()

    async def generate_dialogue(
        self,
        db: AsyncSession,
        character_name: str,
        situation: str,
        player_action: str,
    ) -> str:
        """Generate dialogue for a specific character."""
        character = await self.get_character(db, character_name)

        if not character:
            return f"{character_name} is not available."

        # Get character-specific memories
        memories = await memory_service.search_memories(
            query=f"{character_name} interaction",
            memory_type="character",
            limit=3,
        )

        # Generate dialogue
        dialogue = await llm_service.generate_character_dialogue(
            character_profile={
                "name": character.name,
                "hero_name": character.hero_name,
                "quirk": character.quirk,
                "personality": character.personality,
                "background": character.background,
                "speech_patterns": character.speech_patterns,
            },
            situation=situation,
            player_action=player_action,
            memories=memories,
        )

        # Store interaction in memory
        await memory_service.store_memory(
            session_id=1,  # TODO: Get from context
            text=f"Interaction with {character_name}: {player_action} -> {dialogue}",
            memory_type="character",
            metadata={"character": character_name},
        )

        return dialogue

    async def get_character_reaction(
        self,
        db: AsyncSession,
        character_name: str,
        event: str,
    ) -> str:
        """Get a character's reaction to a world event."""
        character = await self.get_character(db, character_name)

        if not character:
            return ""

        prompt = f"""As {character.name}, how would you react to this event?

Event: {event}

Your personality: {character.personality}
Your current state: {character.current_state}

Respond in character, showing your emotional and practical reaction."""

        response = await llm_service.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=300,
        )

        return response

    async def update_character_state(
        self,
        db: AsyncSession,
        character_name: str,
        updates: Dict[str, Any],
    ):
        """Update a character's current state."""
        character = await self.get_character(db, character_name)

        if not character:
            return

        current_state = character.current_state or {}
        current_state.update(updates)
        character.current_state = current_state

        await db.commit()


character_ai = CharacterAI()
