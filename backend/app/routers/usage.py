"""MHA RP Chatbot - Token Usage Router"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from app.database import get_db
from app.models import User
from app.auth import get_current_user, is_admin
from app.services.token_tracking_service import (
    get_user_usage_summary,
    get_session_usage,
    get_all_users_usage_summary,
)

router = APIRouter(prefix="/api/usage", tags=["usage"])


@router.get("/me")
async def get_my_usage(
    days: int = 30,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get token usage summary for the current user."""
    return await get_user_usage_summary(db, current_user.id, days)


@router.get("/session/{session_id}")
async def get_session_token_usage(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get token usage for a specific session."""
    # Verify session belongs to user (admins can see all)
    from app.models import Session
    from sqlalchemy import select
    
    query = select(Session).where(Session.id == session_id)
    if not is_admin(current_user):
        query = query.where(Session.user_id == current_user.id)
    
    result = await db.execute(query)
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return await get_session_usage(db, session_id)


@router.get("/admin/all-users")
async def get_all_users_usage(
    days: int = 30,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get token usage summary for all users (admin only)."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    return await get_all_users_usage_summary(db, days)


@router.get("/admin/user/{user_id}")
async def get_user_usage_admin(
    user_id: int,
    days: int = 30,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get token usage for a specific user (admin only)."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    return await get_user_usage_summary(db, user_id, days)
