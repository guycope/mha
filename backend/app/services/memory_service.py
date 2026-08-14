"""MHA RP Chatbot - Memory Service (Qdrant + PostgreSQL)"""
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete as sql_delete
from app.config import settings
from app.services.llm_service import llm_service
from app.models import Message, WorldEvent, CharacterMemory, GlobalFact, Session
import uuid
import json
from datetime import datetime, timedelta
import re


class MemoryService:
    """Handles long-term memory using Qdrant for semantic search and PostgreSQL for structured data."""

    def __init__(self):
        self.client = QdrantClient(
            host=settings.qdrant_host,
            port=settings.qdrant_port,
        )
        self.collection_name = "mha_memories"
        if settings.embedding_provider == "openrouter":
            self.vector_size = 1536
        elif settings.embedding_provider == "local":
            self.vector_size = 384
        else:
            self.vector_size = 1536
        self._ensure_collection()

    def _ensure_collection(self):
        """Create Qdrant collection if it doesn't exist."""
        try:
            collections = self.client.get_collections().collections
            if not any(c.name == self.collection_name for c in collections):
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(
                        size=self.vector_size,
                        distance=Distance.COSINE,
                    ),
                )
        except Exception as e:
            print(f"Warning: Could not initialize Qdrant collection: {e}")

    async def store_memory(
        self,
        session_id: int,
        text: str,
        memory_type: str = "conversation",
        metadata: Dict[str, Any] = None,
    ) -> str:
        """Store a memory in both Qdrant (vector) and PostgreSQL (structured)."""
        embedding = await llm_service.embed([text])
        vector = embedding[0]
        memory_id = str(uuid.uuid4())

        point = PointStruct(
            id=uuid.uuid4().int % (2**63),
            vector=vector,
            payload={
                "memory_id": memory_id,
                "session_id": session_id,
                "text": text,
                "memory_type": memory_type,
                "metadata": metadata or {},
            },
        )
        self.client.upsert(
            collection_name=self.collection_name,
            points=[point],
        )
        return memory_id

    async def search_memories(
        self,
        query: str,
        session_id: Optional[int] = None,
        memory_type: Optional[str] = None,
        limit: int = None,
    ) -> List[Dict[str, Any]]:
        """Search for relevant memories using semantic search."""
        limit = limit or settings.memory_top_k
        embedding = await llm_service.embed([query])
        vector = embedding[0]

        from qdrant_client.models import Filter, FieldCondition, MatchValue
        search_filter = None
        if session_id or memory_type:
            conditions = []
            if session_id:
                conditions.append(
                    FieldCondition(key="session_id", match=MatchValue(value=session_id))
                )
            if memory_type:
                conditions.append(
                    FieldCondition(key="memory_type", match=MatchValue(value=memory_type))
                )
            if conditions:
                search_filter = Filter(must=conditions)

        results = self.client.search(
            collection_name=self.collection_name,
            query_vector=vector,
            limit=limit,
            query_filter=search_filter,
        )

        memories = []
        for result in results:
            if result.score >= settings.memory_relevance_threshold:
                memories.append({
                    "text": result.payload["text"],
                    "memory_type": result.payload["memory_type"],
                    "metadata": result.payload["metadata"],
                    "score": result.score,
                })
        return memories

    async def get_recent_messages(
        self,
        db: AsyncSession,
        session_id: int,
        limit: int = 20,  # Increased default from 10 to 20
    ) -> List[Dict[str, str]]:
        """Get recent messages from PostgreSQL for conversation context."""
        result = await db.execute(
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        messages = result.scalars().all()
        messages = list(reversed(messages))
        return [
            {
                "role": "assistant" if msg.role in ["narrator", "character"] else "user",
                "content": msg.content,
            }
            for msg in messages
        ]

    async def get_conversation_summary(
        self,
        db: AsyncSession,
        session_id: int,
        max_messages: int = 50,
    ) -> str:
        """Generate a summary of the conversation for long sessions."""
        # Get all messages up to max_messages
        result = await db.execute(
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.created_at.asc())
            .limit(max_messages)
        )
        messages = result.scalars().all()
        
        if len(messages) < 10:
            return ""  # Not enough messages to summarize
        
        # Create a simple summary by extracting key points
        summary_parts = []
        for i, msg in enumerate(messages):
            if i % 5 == 0:  # Sample every 5th message for summary
                role_desc = "Player" if msg.role == "player" else "Narrator"
                # Truncate long messages
                content = msg.content[:200] + "..." if len(msg.content) > 200 else msg.content
                summary_parts.append(f"{role_desc}: {content}")
        
        return "\n".join(summary_parts)

    async def store_world_event(
        self,
        db: AsyncSession,
        session_id: int,
        event_type: str,
        title: str,
        description: str,
        consequences: Dict = None,
        affected_characters: List[str] = None,
        importance: float = 1.0,
    ) -> int:
        """Store a world event in PostgreSQL and memory."""
        event = WorldEvent(
            session_id=session_id,
            event_type=event_type,
            title=title,
            description=description,
            consequences=consequences or {},
            affected_characters=affected_characters or [],
            importance=importance,
        )
        db.add(event)
        await db.commit()
        await db.refresh(event)

        event_text = f"{title}: {description}"
        await self.store_memory(
            session_id=session_id,
            text=event_text,
            memory_type="event",
            metadata={"event_id": event.id, "importance": importance},
        )
        return event.id

    # --- Character Memory Methods ---

    async def store_character_memories(
        self,
        db: AsyncSession,
        session_id: int,
        character_observations: Dict[str, List[str]],
        in_universe_time: str,
    ):
        """Store per-character memories from an exchange."""
        for char_name, observations in character_observations.items():
            for obs in observations:
                if not obs.strip():
                    continue
                memory = CharacterMemory(
                    session_id=session_id,
                    character_name=char_name,
                    content=obs,
                    importance=0.5,
                    in_universe_time=in_universe_time,
                    memory_type="observation",
                )
                db.add(memory)
        await db.commit()

    async def store_global_facts(
        self,
        db: AsyncSession,
        session_id: int,
        facts: List[str],
        in_universe_time: str,
    ):
        """Store global facts about the world."""
        for fact in facts:
            if not fact.strip():
                continue
            global_fact = GlobalFact(
                session_id=session_id,
                content=fact,
                importance=0.7,
                in_universe_time=in_universe_time,
            )
            db.add(global_fact)
        await db.commit()

    async def get_character_memories(
        self,
        db: AsyncSession,
        session_id: int,
        character_names: List[str],
        limit_per_character: int = 10,
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Get recent memories for specific characters (only those present in scene)."""
        result = {}
        for name in character_names:
            mem_result = await db.execute(
                select(CharacterMemory)
                .where(
                    CharacterMemory.session_id == session_id,
                    CharacterMemory.character_name == name,
                )
                .order_by(CharacterMemory.created_at.desc())
                .limit(limit_per_character)
            )
            memories = mem_result.scalars().all()
            result[name] = [
                {
                    "content": m.content,
                    "importance": m.importance,
                    "in_universe_time": m.in_universe_time,
                    "memory_type": m.memory_type,
                }
                for m in reversed(memories)
            ]
        return result

    async def get_global_facts(
        self,
        db: AsyncSession,
        session_id: int,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Get global facts for the session."""
        result = await db.execute(
            select(GlobalFact)
            .where(GlobalFact.session_id == session_id)
            .order_by(GlobalFact.created_at.desc())
            .limit(limit)
        )
        facts = result.scalars().all()
        return [
            {
                "content": f.content,
                "importance": f.importance,
                "in_universe_time": f.in_universe_time,
            }
            for f in reversed(facts)
        ]

    # --- Time Tracking Methods ---

    @staticmethod
    def parse_time_advance(time_str: str) -> Optional[timedelta]:
        """Parse a time advance string like '30 minutes', '2 hours', '1 day' into a timedelta."""
        if not time_str or time_str.lower() == "null":
            return None

        time_str = time_str.strip().lower()

        patterns = [
            (r'(\d+)\s*minute', 'minutes'),
            (r'(\d+)\s*min', 'minutes'),
            (r'(\d+)\s*hour', 'hours'),
            (r'(\d+)\s*hr', 'hours'),
            (r'(\d+)\s*day', 'days'),
            (r'(\d+)\s*week', 'weeks'),
            (r'(\d+)\s*month', 'days'),  # approximate
        ]

        for pattern, unit in patterns:
            match = re.search(pattern, time_str)
            if match:
                amount = int(match.group(1))
                if unit == 'minutes':
                    return timedelta(minutes=amount)
                elif unit == 'hours':
                    return timedelta(hours=amount)
                elif unit == 'days':
                    return timedelta(days=amount)
                elif unit == 'weeks':
                    return timedelta(weeks=amount)

        return None

    @staticmethod
    def advance_in_universe_time(current_time: Optional[str], advance_str: str) -> str:
        """Advance the in-universe time by the given amount."""
        delta = MemoryService.parse_time_advance(advance_str)
        if delta is None:
            return current_time or datetime.now().isoformat()

        if current_time:
            try:
                current = datetime.fromisoformat(current_time)
            except ValueError:
                current = datetime.now()
        else:
            current = datetime.now()

        new_time = current + delta
        return new_time.isoformat()

    async def extract_memories(
        self,
        db: AsyncSession,
        session_id: int,
        player_action: str,
        narrator_response: str,
        characters_present: List[str],
        in_universe_time: str,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Use LLM to extract character memories and global facts from an exchange."""
        from app.services.seed_data import MHA_PROMPTS

        extraction_prompt = MHA_PROMPTS.get("memory_extraction", "")
        if not extraction_prompt:
            return {"character_observations": {}, "global_facts": [], "time_advance": None}

        formatted = extraction_prompt.format(
            in_universe_time=in_universe_time or "Unknown",
            characters_present=", ".join(characters_present) if characters_present else "None",
            player_action=player_action,
            narrator_response=narrator_response[:2000],  # Truncate to avoid token limits
        )

        try:
            response = await llm_service.chat(
                messages=[
                    {"role": "system", "content": "You are a memory extraction system. Respond ONLY with valid JSON."},
                    {"role": "user", "content": formatted},
                ],
                temperature=0.1,
                max_tokens=1024,
                model=model,
                response_format={"type": "json_object"},
            )

            # Check if response is empty or None
            if not response or response.strip() == "":
                print("Warning: Memory extraction returned empty response")
                return {"character_observations": {}, "global_facts": [], "time_advance": None}

            result = json.loads(response)
            return {
                "character_observations": result.get("character_observations", {}),
                "global_facts": result.get("global_facts", []),
                "time_advance": result.get("time_advance"),
            }
        except json.JSONDecodeError as e:
            print(f"Error extracting memories: Invalid JSON response - {e}")
            print(f"Response was: {response[:200] if response else 'None'}")
            return {"character_observations": {}, "global_facts": [], "time_advance": None}
        except Exception as e:
            print(f"Error extracting memories: {e}")
            return {"character_observations": {}, "global_facts": [], "time_advance": None}


memory_service = MemoryService()
