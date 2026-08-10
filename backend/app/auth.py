"""MHA RP Chatbot - Authentication utilities"""
from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models import User
from app.config import settings

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# OAuth2 scheme
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

# JWT settings
SECRET_KEY = settings.secret_key or "dev-secret-key-change-in-production"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against a hash."""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash a password."""
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Get the current authenticated user from JWT token."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: int = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise credentials_exception
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


async def get_current_admin_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Get the current user, requiring admin role."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user


# Tier limits configuration
TIER_LIMITS = {
    "free_basic": {
        "max_chatbots": 1,
        "max_characters": 2,
        "max_scenarios": 1,
        "max_messages_per_day": 100,
    },
    "free_premium": {
        "max_chatbots": 2,
        "max_characters": 5,
        "max_scenarios": 3,
        "max_messages_per_day": 500,
    },
    "paid_tier1": {
        "max_chatbots": 5,
        "max_characters": 20,
        "max_scenarios": 10,
        "max_messages_per_day": -1,  # unlimited
    },
    "paid_tier2": {
        "max_chatbots": 10,
        "max_characters": 50,
        "max_scenarios": 25,
        "max_messages_per_day": -1,
    },
    "paid_tier3": {
        "max_chatbots": -1,  # unlimited
        "max_characters": -1,
        "max_scenarios": -1,
        "max_messages_per_day": -1,
    },
}


def get_tier_limits(tier: str) -> dict:
    """Get the limits for a given tier."""
    return TIER_LIMITS.get(tier, TIER_LIMITS["free_basic"])


async def check_tier_limit(
    db: AsyncSession,
    user: User,
    resource_type: str,
) -> None:
    """Check if user has reached their tier limit for a resource.
    Raises HTTPException 403 if limit reached."""
    from sqlalchemy import select, func
    from app.models import Player, Scenario, Chatbot
    
    limits = get_tier_limits(user.tier)
    
    if resource_type == "chatbot":
        max_allowed = limits["max_chatbots"]
        if max_allowed == -1:  # unlimited
            return
        # Count chatbots user has access to (all chatbots for now)
        result = await db.execute(select(func.count(Chatbot.id)))
        count = result.scalar() or 0
    elif resource_type == "character":
        max_allowed = limits["max_characters"]
        if max_allowed == -1:
            return
        result = await db.execute(
            select(func.count(Player.id)).where(Player.user_id == user.id)
        )
        count = result.scalar() or 0
    elif resource_type == "scenario":
        max_allowed = limits["max_scenarios"]
        if max_allowed == -1:
            return
        result = await db.execute(
            select(func.count(Scenario.id)).where(Scenario.user_id == user.id)
        )
        count = result.scalar() or 0
    else:
        return
    
    if count >= max_allowed:
        raise HTTPException(
            status_code=403,
            detail=f"Tier limit reached: {user.tier} allows {max_allowed} {resource_type}(s). You have {count}.",
        )
