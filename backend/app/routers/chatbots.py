"""MHA RP Chatbot - Chatbot router"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
from app.database import get_db
from app.models import Chatbot, Prompt, User
from app.schemas import ChatbotCreate, ChatbotResponse, PromptCreate, PromptResponse
from app.services.seed_data import MHA_PROMPTS
from app.auth import get_current_user, check_tier_limit, is_admin

router = APIRouter(prefix="/api/chatbots", tags=["chatbots"])


@router.get("/", response_model=List[ChatbotResponse])
async def list_chatbots(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all available chatbots."""
    result = await db.execute(
        select(Chatbot).where(Chatbot.is_active == True).order_by(Chatbot.name)
    )
    return result.scalars().all()


@router.get("/{chatbot_id}", response_model=ChatbotResponse)
async def get_chatbot(
    chatbot_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a specific chatbot."""
    result = await db.execute(
        select(Chatbot).where(Chatbot.id == chatbot_id)
    )
    chatbot = result.scalar_one_or_none()
    if not chatbot:
        raise HTTPException(status_code=404, detail="Chatbot not found")
    return chatbot


@router.post("/", response_model=ChatbotResponse)
async def create_chatbot(
    chatbot: ChatbotCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new chatbot."""
    # Check tier limit (admins bypass)
    await check_tier_limit(db, current_user, "chatbot")
    
    new_chatbot = Chatbot(
        name=chatbot.name,
        description=chatbot.description,
        icon=chatbot.icon,
        theme_color=chatbot.theme_color,
        system_prompt=chatbot.system_prompt,
    )
    db.add(new_chatbot)
    await db.commit()
    await db.refresh(new_chatbot)

    # Create default prompts for this chatbot
    for prompt_name, prompt_content in MHA_PROMPTS.items():
        prompt = Prompt(
            chatbot_id=new_chatbot.id,
            name=prompt_name,
            content=prompt_content,
        )
        db.add(prompt)
    await db.commit()

    return new_chatbot


@router.put("/{chatbot_id}", response_model=ChatbotResponse)
async def update_chatbot(
    chatbot_id: int,
    chatbot: ChatbotCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a chatbot. Only admins can update chatbots."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Only admins can update chatbots")
    result = await db.execute(
        select(Chatbot).where(Chatbot.id == chatbot_id)
    )
    existing = result.scalar_one_or_none()
    if not existing:
        raise HTTPException(status_code=404, detail="Chatbot not found")

    existing.name = chatbot.name
    existing.description = chatbot.description
    existing.icon = chatbot.icon
    existing.theme_color = chatbot.theme_color
    existing.system_prompt = chatbot.system_prompt
    await db.commit()
    await db.refresh(existing)
    return existing


@router.delete("/{chatbot_id}")
async def delete_chatbot(
    chatbot_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a chatbot and all associated data. Only admins can delete chatbots."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Only admins can delete chatbots")
    result = await db.execute(
        select(Chatbot).where(Chatbot.id == chatbot_id)
    )
    chatbot = result.scalar_one_or_none()
    if not chatbot:
        raise HTTPException(status_code=404, detail="Chatbot not found")

    await db.delete(chatbot)
    await db.commit()
    return {"detail": "Chatbot deleted successfully"}


# Prompt endpoints scoped to chatbot
@router.get("/{chatbot_id}/prompts")
async def get_chatbot_prompts(
    chatbot_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get all prompts for a specific chatbot."""
    result = await db.execute(
        select(Prompt).where(Prompt.chatbot_id == chatbot_id)
    )
    prompts = result.scalars().all()
    return {"prompts": {p.name: p.content for p in prompts}}


@router.put("/{chatbot_id}/prompts/{prompt_name}")
async def update_chatbot_prompt(
    chatbot_id: int,
    prompt_name: str,
    prompt_data: PromptCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a specific prompt for a chatbot."""
    result = await db.execute(
        select(Prompt).where(
            Prompt.chatbot_id == chatbot_id,
            Prompt.name == prompt_name,
        )
    )
    prompt = result.scalar_one_or_none()
    if not prompt:
        # Create new prompt if it doesn't exist
        prompt = Prompt(
            chatbot_id=chatbot_id,
            name=prompt_name,
            content=prompt_data.content,
        )
        db.add(prompt)
    else:
        prompt.content = prompt_data.content
    await db.commit()
    return {"detail": "Prompt updated"}


@router.post("/{chatbot_id}/prompts/reset")
async def reset_chatbot_prompts(
    chatbot_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Reset all prompts for a chatbot to defaults."""
    # Delete existing prompts
    result = await db.execute(
        select(Prompt).where(Prompt.chatbot_id == chatbot_id)
    )
    existing = result.scalars().all()
    for p in existing:
        await db.delete(p)
    await db.commit()

    # Create default prompts
    for prompt_name, prompt_content in MHA_PROMPTS.items():
        prompt = Prompt(
            chatbot_id=chatbot_id,
            name=prompt_name,
            content=prompt_content,
        )
        db.add(prompt)
    await db.commit()
    return {"detail": "Prompts reset to defaults"}
