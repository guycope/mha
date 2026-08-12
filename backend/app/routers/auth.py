"""MHA RP Chatbot - Auth Router"""
from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordRequestForm, OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel, EmailStr
from app.database import get_db
from app.models import User
from app.schemas import UserCreate, UserResponse, TokenResponse
from app.auth import get_password_hash, verify_password, create_access_token, get_current_user, TIER_LIMITS, revoke_token
from app.rate_limiter import limiter, AUTH_RATE_LIMIT
from app.services.two_factor_service import (
    enable_2fa,
    verify_and_activate_2fa,
    disable_2fa,
    verify_2fa_code
)
from app.services.email_service import (
    create_email_verification_token,
    verify_email_token,
    create_password_reset_token,
    verify_password_reset_token,
    mark_password_reset_token_used,
    send_verification_email,
    send_password_reset_email
)
from app.services.audit_service import log_user_registration, log_user_login, log_password_reset, log_email_verification, log_tier_change

router = APIRouter(prefix="/api/auth", tags=["auth"])

# OAuth2 scheme for extracting token from Authorization header
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str


class TierChangeRequest(BaseModel):
    new_tier: str


class TwoFactorVerifyRequest(BaseModel):
    code: str


class TwoFactorLoginRequest(BaseModel):
    email: str
    password: str
    code: str


@router.post("/register", response_model=UserResponse)
@limiter.limit(AUTH_RATE_LIMIT)
async def register(request: Request, user_data: UserCreate, db: AsyncSession = Depends(get_db)):
    """Register a new user and send verification email."""
    # Check if email already exists
    result = await db.execute(select(User).where(User.email == user_data.email))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")

    # Check if username already exists
    result = await db.execute(select(User).where(User.username == user_data.username))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username already taken")

    # Create user (email not verified yet)
    user = User(
        email=user_data.email,
        username=user_data.username,
        password_hash=get_password_hash(user_data.password),
        role="user",
        tier="free_basic",
        email_verified=False
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    # Create and send verification token
    token = await create_email_verification_token(db, user.id)
    await send_verification_email(user, token)

    # Log registration
    await log_user_registration(
        db=db,
        user=user,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent")
    )

    return user


@router.post("/login", response_model=TokenResponse)
@limiter.limit(AUTH_RATE_LIMIT)
async def login(request: Request, form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    """Login with email and password. If 2FA is enabled, returns a flag indicating 2FA is required."""
    # Find user by email
    result = await db.execute(select(User).where(User.email == form_data.username))
    user = result.scalar_one_or_none()

    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")

    # Check if user is soft-deleted
    if user.deleted_at is not None:
        raise HTTPException(status_code=403, detail="User account has been deleted")

    # Check if email is verified
    if not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. Please check your email for verification link."
        )

    # Check if 2FA is enabled
    if user.two_factor_enabled:
        # Return a response indicating 2FA is required
        # The client should then call /login/2fa with the code
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="2FA required. Please provide a 2FA code.",
            headers={"X-2FA-Required": "true"}
        )

    # Create access token
    access_token = create_access_token(data={"sub": user.id})

    # Log successful login
    await log_user_login(
        db=db,
        user=user,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        success=True
    )

    return TokenResponse(
        access_token=access_token,
        user=UserResponse.model_validate(user),
    )


@router.post("/login/2fa", response_model=TokenResponse)
@limiter.limit(AUTH_RATE_LIMIT)
async def login_with_2fa(
    request: Request,
    login_data: TwoFactorLoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """Login with email, password, and 2FA code."""
    # Find user by email
    result = await db.execute(select(User).where(User.email == login_data.email))
    user = result.scalar_one_or_none()

    if not user or not verify_password(login_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")

    # Check if user is soft-deleted
    if user.deleted_at is not None:
        raise HTTPException(status_code=403, detail="User account has been deleted")

    # Check if email is verified
    if not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. Please check your email for verification link."
        )

    # Check if 2FA is enabled
    if not user.two_factor_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="2FA is not enabled for this user"
        )

    # Verify 2FA code
    valid = await verify_2fa_code(db, user, login_data.code)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid 2FA code",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Create access token
    access_token = create_access_token(data={"sub": user.id})

    # Log successful login
    await log_user_login(
        db=db,
        user=user,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        success=True
    )

    return TokenResponse(
        access_token=access_token,
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Get current user profile."""
    return current_user


@router.put("/me", response_model=UserResponse)
async def update_me(
    update_data: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update current user profile."""
    if "username" in update_data:
        # Check if username is taken
        result = await db.execute(select(User).where(User.username == update_data["username"], User.id != current_user.id))
        if result.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="Username already taken")
        current_user.username = update_data["username"]
    
    if "email" in update_data:
        # Check if email is taken
        result = await db.execute(select(User).where(User.email == update_data["email"], User.id != current_user.id))
        if result.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="Email already registered")
        current_user.email = update_data["email"]
    
    if "password" in update_data and update_data["password"]:
        current_user.password_hash = get_password_hash(update_data["password"])
    
    await db.commit()
    await db.refresh(current_user)
    return current_user


@router.get("/verify-email")
async def verify_email(token: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Verify user email address using token from email."""
    user = await verify_email_token(db, token)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")
    
    # Log email verification
    await log_email_verification(
        db=db,
        user=user,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent")
    )
    
    return {"message": "Email verified successfully. You can now log in."}


@router.post("/resend-verification")
@limiter.limit(AUTH_RATE_LIMIT)
async def resend_verification(
    request: Request,
    email_data: PasswordResetRequest,
    db: AsyncSession = Depends(get_db)
):
    """Resend verification email."""
    result = await db.execute(select(User).where(User.email == email_data.email))
    user = result.scalar_one_or_none()
    
    if not user:
        # Don't reveal if email exists or not
        return {"message": "If the email exists, a verification link has been sent."}
    
    if user.email_verified:
        return {"message": "Email is already verified."}
    
    # Create and send new verification token
    token = await create_email_verification_token(db, user.id)
    await send_verification_email(user, token)
    
    return {"message": "If the email exists, a verification link has been sent."}


@router.post("/forgot-password")
@limiter.limit(AUTH_RATE_LIMIT)
async def forgot_password(
    request: Request,
    email_data: PasswordResetRequest,
    db: AsyncSession = Depends(get_db)
):
    """Request password reset email."""
    result = await db.execute(select(User).where(User.email == email_data.email))
    user = result.scalar_one_or_none()
    
    if not user:
        # Don't reveal if email exists or not
        return {"message": "If the email exists, a password reset link has been sent."}
    
    # Create and send password reset token
    token = await create_password_reset_token(db, user.id)
    await send_password_reset_email(user, token)
    
    return {"message": "If the email exists, a password reset link has been sent."}


@router.post("/reset-password")
@limiter.limit(AUTH_RATE_LIMIT)
async def reset_password(
    request: Request,
    reset_data: PasswordResetConfirm,
    db: AsyncSession = Depends(get_db)
):
    """Reset password using token from email."""
    user = await verify_password_reset_token(db, reset_data.token)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")
    
    # Update password
    user.password_hash = get_password_hash(reset_data.new_password)
    
    # Mark token as used
    await mark_password_reset_token_used(db, reset_data.token)
    
    # Log password reset
    await log_password_reset(
        db=db,
        user=user,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent")
    )
    
    await db.commit()
    
    return {"message": "Password reset successfully. You can now log in with your new password."}


@router.put("/change-tier", response_model=UserResponse)
async def change_own_tier(
    request: Request,
    tier_data: TierChangeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Change the current user's own tier."""
    # Validate the new tier
    if tier_data.new_tier not in TIER_LIMITS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid tier. Must be one of: {', '.join(TIER_LIMITS.keys())}"
        )
    
    # Check if tier is actually changing
    if current_user.tier == tier_data.new_tier:
        raise HTTPException(
            status_code=400,
            detail="User is already on this tier"
        )
    
    old_tier = current_user.tier
    current_user.tier = tier_data.new_tier
    
    # Log the tier change
    await log_tier_change(
        db=db,
        admin_user=current_user,  # User is changing their own tier
        target_user=current_user,
        old_tier=old_tier,
        new_tier=tier_data.new_tier,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent")
    )
    
    await db.commit()
    await db.refresh(current_user)
    
    return current_user


@router.post("/logout")
async def logout(
    request: Request,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Logout and revoke the current JWT token."""
    # Revoke the current token
    await revoke_token(token, current_user.id, db)
    
    return {"message": "Successfully logged out"}


@router.post("/2fa/enable")
async def enable_two_factor(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Enable 2FA for the current user. Returns secret and QR code URI."""
    if current_user.two_factor_enabled:
        raise HTTPException(
            status_code=400,
            detail="2FA is already enabled"
        )
    
    result = await enable_2fa(db, current_user)
    return result


@router.post("/2fa/verify")
async def verify_two_factor(
    verify_data: TwoFactorVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Verify a 2FA code to complete 2FA setup."""
    if current_user.two_factor_enabled:
        raise HTTPException(
            status_code=400,
            detail="2FA is already enabled"
        )
    
    if not current_user.two_factor_secret:
        raise HTTPException(
            status_code=400,
            detail="2FA setup not initiated. Call /2fa/enable first."
        )
    
    success = await verify_and_activate_2fa(db, current_user, verify_data.code)
    if not success:
        raise HTTPException(
            status_code=400,
            detail="Invalid 2FA code"
        )
    
    return {"message": "2FA successfully enabled"}


@router.post("/2fa/disable")
async def disable_two_factor(
    verify_data: TwoFactorVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Disable 2FA for the current user. Requires a valid 2FA code."""
    if not current_user.two_factor_enabled:
        raise HTTPException(
            status_code=400,
            detail="2FA is not enabled"
        )
    
    # Verify the code before disabling
    valid = await verify_2fa_code(db, current_user, verify_data.code)
    if not valid:
        raise HTTPException(
            status_code=400,
            detail="Invalid 2FA code"
        )
    
    await disable_2fa(db, current_user)
    return {"message": "2FA successfully disabled"}


@router.get("/2fa/status")
async def get_two_factor_status(
    current_user: User = Depends(get_current_user),
):
    """Get the current 2FA status for the user."""
    return {
        "two_factor_enabled": current_user.two_factor_enabled,
        "two_factor_secret_set": current_user.two_factor_secret is not None
    }
