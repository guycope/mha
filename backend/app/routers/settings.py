"""MHA RP Chatbot - Global Settings Router"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models import GlobalSettings
from app.schemas import GlobalSettingsUpdate, GlobalSettingsResponse

router = APIRouter(prefix="/api/settings", tags=["settings"])


async def _get_or_create_settings(db: AsyncSession) -> GlobalSettings:
    """Get the global settings row, creating it if it doesn't exist."""
    result = await db.execute(select(GlobalSettings).limit(1))
    settings = result.scalar_one_or_none()
    if not settings:
        settings = GlobalSettings()
        db.add(settings)
        await db.commit()
        await db.refresh(settings)
    return settings


@router.get("/", response_model=GlobalSettingsResponse)
async def get_settings(db: AsyncSession = Depends(get_db)):
    """Get global settings."""
    return await _get_or_create_settings(db)


@router.put("/", response_model=GlobalSettingsResponse)
async def update_settings(
    data: GlobalSettingsUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update global settings."""
    settings = await _get_or_create_settings(db)

    if data.general_prompt is not None:
        settings.general_prompt = data.general_prompt
    if data.content_guidelines_sfw is not None:
        settings.content_guidelines_sfw = data.content_guidelines_sfw
    if data.content_guidelines_nsfw is not None:
        settings.content_guidelines_nsfw = data.content_guidelines_nsfw
    if data.content_mode is not None:
        settings.content_mode = data.content_mode

    await db.commit()
    await db.refresh(settings)
    return settings
