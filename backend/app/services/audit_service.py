"""MHA RP Chatbot - Audit Service"""
from typing import Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import AuditLog, User


async def log_admin_action(
    db: AsyncSession,
    action: str,
    admin_user: Optional[User] = None,
    target_user: Optional[User] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None
) -> None:
    """
    Log an admin action or security event.
    
    Args:
        db: Database session
        action: Action performed (e.g., "user_created", "user_deleted", "role_changed")
        admin_user: Admin user who performed the action (None for system events)
        target_user: User affected by the action (if applicable)
        details: Additional context about the action
        ip_address: IP address of the request
        user_agent: User agent string from the request
    """
    audit_log = AuditLog(
        user_id=admin_user.id if admin_user else None,
        action=action,
        target_user_id=target_user.id if target_user else None,
        details=details or {},
        ip_address=ip_address,
        user_agent=user_agent
    )
    db.add(audit_log)
    await db.commit()


async def log_user_registration(
    db: AsyncSession,
    user: User,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None
) -> None:
    """Log user registration event."""
    await log_admin_action(
        db=db,
        action="user_registered",
        target_user=user,
        details={"email": user.email, "username": user.username},
        ip_address=ip_address,
        user_agent=user_agent
    )


async def log_user_login(
    db: AsyncSession,
    user: User,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    success: bool = True
) -> None:
    """Log user login attempt."""
    await log_admin_action(
        db=db,
        action="user_login_success" if success else "user_login_failed",
        target_user=user,
        details={"email": user.email},
        ip_address=ip_address,
        user_agent=user_agent
    )


async def log_user_deletion(
    db: AsyncSession,
    admin_user: User,
    target_user: User,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None
) -> None:
    """Log user deletion by admin."""
    await log_admin_action(
        db=db,
        action="user_deleted",
        admin_user=admin_user,
        target_user=target_user,
        details={"email": target_user.email, "username": target_user.username},
        ip_address=ip_address,
        user_agent=user_agent
    )


async def log_role_change(
    db: AsyncSession,
    admin_user: User,
    target_user: User,
    old_role: str,
    new_role: str,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None
) -> None:
    """Log role change by admin."""
    await log_admin_action(
        db=db,
        action="role_changed",
        admin_user=admin_user,
        target_user=target_user,
        details={
            "email": target_user.email,
            "old_role": old_role,
            "new_role": new_role
        },
        ip_address=ip_address,
        user_agent=user_agent
    )


async def log_tier_change(
    db: AsyncSession,
    admin_user: User,
    target_user: User,
    old_tier: str,
    new_tier: str,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None
) -> None:
    """Log tier change by admin."""
    await log_admin_action(
        db=db,
        action="tier_changed",
        admin_user=admin_user,
        target_user=target_user,
        details={
            "email": target_user.email,
            "old_tier": old_tier,
            "new_tier": new_tier
        },
        ip_address=ip_address,
        user_agent=user_agent
    )


async def log_password_reset(
    db: AsyncSession,
    user: User,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None
) -> None:
    """Log password reset event."""
    await log_admin_action(
        db=db,
        action="password_reset",
        target_user=user,
        details={"email": user.email},
        ip_address=ip_address,
        user_agent=user_agent
    )


async def log_email_verification(
    db: AsyncSession,
    user: User,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None
) -> None:
    """Log email verification event."""
    await log_admin_action(
        db=db,
        action="email_verified",
        target_user=user,
        details={"email": user.email},
        ip_address=ip_address,
        user_agent=user_agent
    )
