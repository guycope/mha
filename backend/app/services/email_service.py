"""MHA RP Chatbot - Email Service"""
import secrets
import string
from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import User, EmailVerificationToken, PasswordResetToken
from app.config import settings


def generate_secure_token(length: int = 32) -> str:
    """Generate a secure random token."""
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(length))


async def create_email_verification_token(db: AsyncSession, user_id: int) -> str:
    """Create an email verification token for a user."""
    # Invalidate any existing tokens
    result = await db.execute(
        select(EmailVerificationToken).where(
            EmailVerificationToken.user_id == user_id,
            EmailVerificationToken.used == False
        )
    )
    existing_tokens = result.scalars().all()
    for token in existing_tokens:
        token.used = True
    
    # Create new token (valid for 24 hours)
    token_string = generate_secure_token()
    token = EmailVerificationToken(
        user_id=user_id,
        token=token_string,
        expires_at=datetime.utcnow() + timedelta(hours=24)
    )
    db.add(token)
    await db.commit()
    
    return token_string


async def verify_email_token(db: AsyncSession, token: str) -> Optional[User]:
    """Verify an email verification token and return the user if valid."""
    result = await db.execute(
        select(EmailVerificationToken).where(
            EmailVerificationToken.token == token,
            EmailVerificationToken.used == False,
            EmailVerificationToken.expires_at > datetime.utcnow()
        )
    )
    token_obj = result.scalar_one_or_none()
    
    if not token_obj:
        return None
    
    # Mark token as used
    token_obj.used = True
    
    # Get user and mark email as verified
    result = await db.execute(select(User).where(User.id == token_obj.user_id))
    user = result.scalar_one_or_none()
    
    if user:
        user.email_verified = True
        await db.commit()
    
    return user


async def create_password_reset_token(db: AsyncSession, user_id: int) -> str:
    """Create a password reset token for a user."""
    # Invalidate any existing tokens
    result = await db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user_id,
            PasswordResetToken.used == False
        )
    )
    existing_tokens = result.scalars().all()
    for token in existing_tokens:
        token.used = True
    
    # Create new token (valid for 1 hour)
    token_string = generate_secure_token()
    token = PasswordResetToken(
        user_id=user_id,
        token=token_string,
        expires_at=datetime.utcnow() + timedelta(hours=1)
    )
    db.add(token)
    await db.commit()
    
    return token_string


async def verify_password_reset_token(db: AsyncSession, token: str) -> Optional[User]:
    """Verify a password reset token and return the user if valid."""
    result = await db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token == token,
            PasswordResetToken.used == False,
            PasswordResetToken.expires_at > datetime.utcnow()
        )
    )
    token_obj = result.scalar_one_or_none()
    
    if not token_obj:
        return None
    
    # Get user
    result = await db.execute(select(User).where(User.id == token_obj.user_id))
    user = result.scalar_one_or_none()
    
    return user


async def mark_password_reset_token_used(db: AsyncSession, token: str) -> None:
    """Mark a password reset token as used."""
    result = await db.execute(
        select(PasswordResetToken).where(PasswordResetToken.token == token)
    )
    token_obj = result.scalar_one_or_none()
    if token_obj:
        token_obj.used = True
        await db.commit()


async def send_verification_email(user: User, token: str) -> bool:
    """
    Send verification email to user.
    
    TODO: Implement actual email sending with SMTP or email service.
    For now, this is a placeholder that logs the verification link.
    
    In production, use:
    - SMTP (smtplib)
    - SendGrid API
    - AWS SES
    - Mailgun API
    """
    verification_link = f"http://localhost:8000/api/auth/verify-email?token={token}"
    
    # TODO: Replace with actual email sending
    print(f"\n{'='*60}")
    print(f"EMAIL VERIFICATION FOR: {user.email}")
    print(f"Verification Link: {verification_link}")
    print(f"{'='*60}\n")
    
    # In production, implement actual email sending:
    # import smtplib
    # from email.mime.text import MIMEText
    # 
    # msg = MIMEText(f"Click here to verify your email: {verification_link}")
    # msg['Subject'] = 'Verify your email address'
    # msg['From'] = 'noreply@mha-chatbot.com'
    # msg['To'] = user.email
    # 
    # with smtplib.SMTP('smtp.example.com', 587) as server:
    #     server.starttls()
    #     server.login('username', 'password')
    #     server.send_message(msg)
    
    return True


async def send_password_reset_email(user: User, token: str) -> bool:
    """
    Send password reset email to user.
    
    TODO: Implement actual email sending with SMTP or email service.
    For now, this is a placeholder that logs the reset link.
    """
    reset_link = f"http://localhost:8000/api/auth/reset-password?token={token}"
    
    # TODO: Replace with actual email sending
    print(f"\n{'='*60}")
    print(f"PASSWORD RESET FOR: {user.email}")
    print(f"Reset Link: {reset_link}")
    print(f"{'='*60}\n")
    
    return True
