"""MHA RP Chatbot - Two-Factor Authentication Service"""
import pyotp
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import User


def generate_totp_secret() -> str:
    """Generate a new TOTP secret key."""
    return pyotp.random_base32()


def get_totp_uri(secret: str, email: str, issuer: str = "MHA RP Chatbot") -> str:
    """Generate a TOTP URI for QR code generation."""
    totp = pyotp.TOTP(secret)
    return totp.provisioning_uri(name=email, issuer_name=issuer)


def verify_totp_code(secret: str, code: str) -> bool:
    """Verify a TOTP code against a secret."""
    totp = pyotp.TOTP(secret)
    return totp.verify(code)


async def enable_2fa(db: AsyncSession, user: User) -> dict:
    """
    Enable 2FA for a user.
    Returns the secret and provisioning URI.
    """
    # Generate a new secret
    secret = generate_totp_secret()
    
    # Store the secret (but don't enable 2FA yet - user needs to verify first)
    user.two_factor_secret = secret
    await db.commit()
    
    # Generate provisioning URI for QR code
    uri = get_totp_uri(secret, user.email)
    
    return {
        "secret": secret,
        "uri": uri,
        "message": "Scan the QR code with your authenticator app, then verify with a code to complete setup"
    }


async def verify_and_activate_2fa(db: AsyncSession, user: User, code: str) -> bool:
    """
    Verify a TOTP code and activate 2FA for the user.
    Returns True if successful, False otherwise.
    """
    if not user.two_factor_secret:
        return False
    
    # Verify the code
    if verify_totp_code(user.two_factor_secret, code):
        user.two_factor_enabled = True
        await db.commit()
        return True
    
    return False


async def disable_2fa(db: AsyncSession, user: User) -> None:
    """Disable 2FA for a user."""
    user.two_factor_enabled = False
    user.two_factor_secret = None
    await db.commit()


async def verify_2fa_code(db: AsyncSession, user: User, code: str) -> bool:
    """
    Verify a 2FA code for login.
    Returns True if valid, False otherwise.
    """
    if not user.two_factor_enabled or not user.two_factor_secret:
        return False
    
    return verify_totp_code(user.two_factor_secret, code)
