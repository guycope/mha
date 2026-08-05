"""MHA RP Chatbot - Database models"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Float, Boolean, ForeignKey, JSON
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.database import Base


class Player(Base):
    __tablename__ = "players"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    hero_name = Column(String(100))
    quirk = Column(String(200))
    quirk_description = Column(Text)
    quirk_positives = Column(Text)
    quirk_negatives = Column(Text)
    age = Column(Integer)
    gender = Column(String(50))
    national_origin = Column(String(100))
    appearance = Column(Text)
    background = Column(Text)
    stats = Column(JSON, default=dict)  # {strength, intelligence, creativity, etc.}
    inventory = Column(JSON, default=list)
    relationships = Column(JSON, default=dict)  # {character_name: affinity_score}
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    sessions = relationship("Session", back_populates="player", cascade="all, delete-orphan")


class Session(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    title = Column(String(200))
    current_location = Column(String(200))
    current_arc = Column(String(200))
    world_state = Column(JSON, default=dict)  # Dynamic world conditions
    active_quests = Column(JSON, default=list)
    completed_quests = Column(JSON, default=list)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    player = relationship("Player", back_populates="sessions")
    messages = relationship("Message", back_populates="session", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=False)
    role = Column(String(20), nullable=False)  # player, narrator, character, system
    character_name = Column(String(100))  # Which character is speaking (if role=character)
    content = Column(Text, nullable=False)
    is_memorable = Column(Boolean, default=False)  # Flagged for long-term memory
    created_at = Column(DateTime, server_default=func.now())

    session = relationship("Session", back_populates="messages")


class Character(Base):
    __tablename__ = "characters"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False, unique=True)
    hero_name = Column(String(100))
    quirk = Column(String(200))
    personality = Column(Text)
    background = Column(Text)
    speech_patterns = Column(Text)  # How they talk, catchphrases
    relationships = Column(JSON, default=dict)  # {other_character: relationship_type}
    current_state = Column(JSON, default=dict)  # Location, mood, active plot
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class WorldEvent(Base):
    __tablename__ = "world_events"

    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("sessions.id"))
    event_type = Column(String(50))  # battle, discovery, choice, consequence, etc.
    title = Column(String(200))
    description = Column(Text)
    consequences = Column(JSON, default=dict)  # What changed because of this event
    affected_characters = Column(JSON, default=list)
    importance = Column(Float, default=1.0)  # 0.0 to 1.0
    created_at = Column(DateTime, server_default=func.now())


class Scenario(Base):
    __tablename__ = "scenarios"

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    introduction = Column(Text)  # Opening scenario text
    location = Column(String(200))
    initial_state = Column(JSON, default=dict)  # Initial world state
    active_characters = Column(JSON, default=list)  # Character names present (empty = dynamic selection)
    character_pool = Column(String(50), default="all")  # "all", "ua_students", "pro_heroes", "villains", "custom"
    custom_character_list = Column(Text)  # Comma-separated list for custom pool
    max_characters = Column(Integer, default=10)  # Max characters to include dynamically
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
