"""MHA RP Chatbot - Memory Service (Qdrant + PostgreSQL)"""
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.config import settings
from app.services.llm_service import llm_service
from app.models import Message, WorldEvent
import uuid
import json


class MemoryService:
    """Handles long-term memory using Qdrant for semantic search and PostgreSQL for structured data."""

    def __init__(self):
        self.client = QdrantClient(
            host=settings.qdrant_host,
            port=settings.qdrant_port,
        )
        self.collection_name = "mha_memories"
        # Vector size depends on embedding provider
        # OpenAI text-embedding-3-small: 1536
        # Local all-MiniLM-L6-v2: 384
        # OpenRouter Nemotron-3-embed-1b: 1536
        if settings.embedding_provider == "openrouter":
            self.vector_size = 1536  # Nemotron-3-embed-1b uses 1536 dimensions
        elif settings.embedding_provider == "local":
            self.vector_size = 384  # all-MiniLM-L6-v2 uses 384 dimensions
        else:
            self.vector_size = 1536  # OpenAI default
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
        memory_type: str = "conversation",  # conversation, event, character, world
        metadata: Dict[str, Any] = None,
    ) -> str:
        """Store a memory in both Qdrant (vector) and PostgreSQL (structured)."""
        # Generate embedding
        embedding = await llm_service.embed([text])
        vector = embedding[0]

        # Create memory ID
        memory_id = str(uuid.uuid4())

        # Store in Qdrant
        point = PointStruct(
            id=uuid.uuid4().int % (2**63),  # Qdrant needs integer IDs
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

        # Generate query embedding
        embedding = await llm_service.embed([query])
        vector = embedding[0]

        # Build search filter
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

        # Search Qdrant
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
        limit: int = 10,
    ) -> List[Dict[str, str]]:
        """Get recent messages from PostgreSQL for conversation context."""
        result = await db.execute(
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        messages = result.scalars().all()

        # Reverse to chronological order
        messages = list(reversed(messages))

        return [
            {
                "role": "assistant" if msg.role in ["narrator", "character"] else "user",
                "content": msg.content,
            }
            for msg in messages
        ]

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

        # Also store in vector memory
        event_text = f"{title}: {description}"
        await self.store_memory(
            session_id=session_id,
            text=event_text,
            memory_type="event",
            metadata={"event_id": event.id, "importance": importance},
        )

        return event.id


memory_service = MemoryService()
