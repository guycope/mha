"""MHA RP Chatbot - Users Router (Admin)"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
from datetime import datetime
from app.database import get_db
from app.models import User, AuditLog
from app.schemas import UserResponse, UserUpdate
from app.auth import get_current_admin_user, get_password_hash
from app.services.audit_service import log_user_deletion, log_role_change, log_tier_change

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/", response_model=List[UserResponse])
async def list_users(
    include_deleted: bool = False,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """List all users (admin only). Optionally include soft-deleted users."""
    query = select(User)
    if not include_deleted:
        query = query.where(User.deleted_at.is_(None))
    query = query.order_by(User.created_at.desc())
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a user by ID (admin only)."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.deleted_at is not None:
        raise HTTPException(status_code=404, detail="User has been deleted")
    return user


@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    user_data: UserUpdate,
    request: Request,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a user (admin only)."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.deleted_at is not None:
        raise HTTPException(status_code=404, detail="User has been deleted")

    # Track changes for audit log
    old_role = user.role
    old_tier = user.tier

    # Update fields
    if user_data.email is not None:
        user.email = user_data.email
    if user_data.username is not None:
        user.username = user_data.username
    if user_data.password is not None:
        user.password_hash = get_password_hash(user_data.password)
    if user_data.role is not None and user_data.role != old_role:
        user.role = user_data.role
        await log_role_change(
            db=db,
            admin_user=admin,
            target_user=user,
            old_role=old_role,
            new_role=user_data.role,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent")
        )
    if user_data.tier is not None and user_data.tier != old_tier:
        user.tier = user_data.tier
        await log_tier_change(
            db=db,
            admin_user=admin,
            target_user=user,
            old_tier=old_tier,
            new_tier=user_data.tier,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent")
        )
    if user_data.is_active is not None:
        user.is_active = user_data.is_active

    await db.commit()
    await db.refresh(user)
    return user


@router.delete("/{user_id}")
async def delete_user(
    user_id: int,
    request: Request,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Soft delete a user (admin only)."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.deleted_at is not None:
        raise HTTPException(status_code=400, detail="User is already deleted")

    # Log deletion before soft deleting
    await log_user_deletion(
        db=db,
        admin_user=admin,
        target_user=user,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent")
    )

    # Soft delete: set deleted_at timestamp and deactivate user
    user.deleted_at = datetime.utcnow()
    user.is_active = False
    await db.commit()
    await db.refresh(user)
    return {"detail": "User deleted (soft delete)", "deleted_at": user.deleted_at.isoformat()}


@router.get("/deleted/list", response_model=List[UserResponse])
async def list_deleted_users(
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """List all soft-deleted users (admin only)."""
    result = await db.execute(
        select(User)
        .where(User.deleted_at.isnot(None))
        .order_by(User.deleted_at.desc())
    )
    return result.scalars().all()


@router.post("/{user_id}/restore", response_model=UserResponse)
async def restore_user(
    user_id: int,
    request: Request,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Restore a soft-deleted user (admin only)."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.deleted_at is None:
        raise HTTPException(status_code=400, detail="User is not deleted")

    # Restore user: clear deleted_at and reactivate
    user.deleted_at = None
    user.is_active = True
    await db.commit()
    await db.refresh(user)
    
    # Log restoration
    from app.services.audit_service import log_admin_action
    await log_admin_action(
        db=db,
        action="user_restored",
        admin_user=admin,
        target_user=user,
        details={"email": user.email, "username": user.username},
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent")
    )
    
    return user


@router.get("/audit-logs")
async def get_audit_logs(
    limit: int = 100,
    offset: int = 0,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Get audit logs (admin only)."""
    result = await db.execute(
        select(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    logs = result.scalars().all()
    
    # Format logs with user information
    formatted_logs = []
    for log in logs:
        # Get admin user info if available
        admin_info = None
        if log.user_id:
            admin_result = await db.execute(select(User).where(User.id == log.user_id))
            admin_user = admin_result.scalar_one_or_none()
            if admin_user:
                admin_info = {"id": admin_user.id, "username": admin_user.username, "email": admin_user.email}
        
        # Get target user info if available
        target_info = None
        if log.target_user_id:
            target_result = await db.execute(select(User).where(User.id == log.target_user_id))
            target_user = target_result.scalar_one_or_none()
            if target_user:
                target_info = {"id": target_user.id, "username": target_user.username, "email": target_user.email}
        
        formatted_logs.append({
            "id": log.id,
            "action": log.action,
            "admin": admin_info,
            "target_user": target_info,
            "details": log.details,
            "ip_address": log.ip_address,
            "user_agent": log.user_agent,
            "created_at": log.created_at.isoformat() if log.created_at else None
        })
    
    return {"logs": formatted_logs, "total": len(formatted_logs)}
