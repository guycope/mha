"""MHA RP Chatbot - Prompt Management (chatbot-scoped)"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Dict, Optional
from pydantic import BaseModel
from app.database import get_db
from app.models import Prompt
from app.services.seed_data import MHA_PROMPTS

router = APIRouter(prefix="/api/prompts", tags=["prompts"])


class PromptUpdate(BaseModel):
    name: str
    content: str


class PromptsResponse(BaseModel):
    prompts: Dict[str, str]


@router.get("/", response_model=PromptsResponse)
async def get_prompts(
    chatbot_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    """Get all prompts, optionally filtered by chatbot. Falls back to defaults."""
    query = select(Prompt)
    if chatbot_id is not None:
        query = query.where(Prompt.chatbot_id == chatbot_id)
    result = await db.execute(query)
    prompts = result.scalars().all()
    if prompts:
        return PromptsResponse(prompts={p.name: p.content for p in prompts})
    # Return defaults if no prompts found
    return PromptsResponse(prompts=MHA_PROMPTS)


@router.get("/{prompt_name}")
async def get_prompt(
    prompt_name: str,
    chatbot_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    """Get a specific prompt by name."""
    query = select(Prompt).where(Prompt.name == prompt_name)
    if chatbot_id is not None:
        query = query.where(Prompt.chatbot_id == chatbot_id)
    result = await db.execute(query)
    prompt = result.scalar_one_or_none()
    if not prompt:
        return {"name": prompt_name, "content": MHA_PROMPTS.get(prompt_name, "")}
    return {"name": prompt.name, "content": prompt.content}


@router.put("/{prompt_name}")
async def update_prompt(
    prompt_name: str,
    update: PromptUpdate,
    chatbot_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    """Update a prompt."""
    query = select(Prompt).where(Prompt.name == prompt_name)
    if chatbot_id is not None:
        query = query.where(Prompt.chatbot_id == chatbot_id)
    result = await db.execute(query)
    prompt = result.scalar_one_or_none()
    if not prompt:
        if chatbot_id is None:
            raise HTTPException(status_code=400, detail="chatbot_id required to create new prompts")
        prompt = Prompt(
            chatbot_id=chatbot_id,
            name=prompt_name,
            content=update.content,
        )
        db.add(prompt)
    else:
        prompt.content = update.content
    await db.commit()
    return {"message": "Prompt updated", "name": prompt_name}


@router.post("/reset")
async def reset_prompts(
    chatbot_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    """Reset prompts to defaults."""
    if chatbot_id is not None:
        result = await db.execute(
            select(Prompt).where(Prompt.chatbot_id == chatbot_id)
        )
        existing = result.scalars().all()
        for p in existing:
            await db.delete(p)
        await db.commit()
        for name, content in MHA_PROMPTS.items():
            prompt = Prompt(chatbot_id=chatbot_id, name=name, content=content)
            db.add(prompt)
        await db.commit()
    return {"message": "Prompts reset to defaults"}
