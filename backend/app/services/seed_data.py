"""MHA RP Chatbot - Seed Data"""
from sqlalchemy import select
from app.database import async_session
from app.models import Character
from app.services.character_database import import_mha_characters


async def seed_initial_data():
    """Seed the database with initial MHA characters if empty."""
    async with async_session() as session:
        await import_mha_characters(session)
