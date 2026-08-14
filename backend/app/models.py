"""MHA RP Chatbot - Database models"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Float, Boolean, ForeignKey, JSON, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.database import Base


class GlobalSettings(Base):
    """Global settings that apply to ALL chatbots."""
    __tablename__ = "global_settings"

    id = Column(Integer, primary_key=True)
    general_prompt = Column(Text, default="")  # General narrator instructions for all chatbots
    content_guidelines_sfw = Column(Text, default="")  # SFW content guidelines
    content_guidelines_nsfw = Column(Text, default="")  # NSFW content guidelines
    content_mode = Column(String(20), default="sfw")  # "sfw" or "nsfw"
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class User(Base):
    """User accounts with roles and subscription tiers."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="user")  # "admin" or "user"
    tier = Column(String(30), default="free_basic")  # free_basic, free_premium, paid_tier1, paid_tier2, paid_tier3
    is_active = Column(Boolean, default=True)
    email_verified = Column(Boolean, default=False)  # Email verification status
    deleted_at = Column(DateTime, nullable=True)  # Soft delete timestamp
    # 2FA fields
    two_factor_enabled = Column(Boolean, default=False)  # Whether 2FA is enabled
    two_factor_secret = Column(String(32), nullable=True)  # TOTP secret key
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    players = relationship("Player", back_populates="user", cascade="all, delete-orphan")
    scenarios = relationship("Scenario", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")


class Chatbot(Base):
    __tablename__ = "chatbots"

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    icon = Column(String(100))  # emoji or icon identifier
    theme_color = Column(String(50))  # hex color for theming
    system_prompt = Column(Text)  # General system prompt for ALL chatbots (shared concept, stored per-chatbot for customization)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    players = relationship("Player", back_populates="chatbot", cascade="all, delete-orphan")
    characters = relationship("Character", back_populates="chatbot", cascade="all, delete-orphan")
    scenarios = relationship("Scenario", back_populates="chatbot", cascade="all, delete-orphan")
    sessions = relationship("Session", back_populates="chatbot", cascade="all, delete-orphan")
    prompts = relationship("Prompt", back_populates="chatbot", cascade="all, delete-orphan")


class Prompt(Base):
    __tablename__ = "prompts"

    id = Column(Integer, primary_key=True)
    chatbot_id = Column(Integer, ForeignKey("chatbots.id"), nullable=False)
    name = Column(String(100), nullable=False)  # narrator, narrator_speak, narrator_act, etc.
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    chatbot = relationship("Chatbot", back_populates="prompts")


class Player(Base):
    __tablename__ = "players"
    __table_args__ = (
        UniqueConstraint('user_id', 'hero_name', name='uq_user_hero_name'),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    chatbot_id = Column(Integer, ForeignKey("chatbots.id"), nullable=False)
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

    user = relationship("User", back_populates="players")
    chatbot = relationship("Chatbot", back_populates="players")
    sessions = relationship("Session", back_populates="player", cascade="all, delete-orphan")


class Session(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    chatbot_id = Column(Integer, ForeignKey("chatbots.id"), nullable=False)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    scenario_id = Column(Integer, ForeignKey("scenarios.id"), nullable=True)
    title = Column(String(200))
    current_location = Column(String(200))
    current_arc = Column(String(200))
    world_state = Column(JSON, default=dict)  # Dynamic world conditions
    in_universe_time = Column(String(50))  # ISO datetime string for in-universe time tracking
    active_quests = Column(JSON, default=list)
    completed_quests = Column(JSON, default=list)
    difficulty_level = Column(Integer, default=5)  # 1-10 scale: 1=Very Easy, 5=Normal, 10=Extreme
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    user = relationship("User", back_populates="sessions")
    chatbot = relationship("Chatbot", back_populates="sessions")
    player = relationship("Player", back_populates="sessions")
    scenario = relationship("Scenario", back_populates="sessions")
    messages = relationship("Message", back_populates="session", cascade="all, delete-orphan")
    character_memories = relationship("CharacterMemory", back_populates="session", cascade="all, delete-orphan")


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
    chatbot_id = Column(Integer, ForeignKey("chatbots.id"), nullable=False)
    name = Column(String(100), nullable=False)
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

    chatbot = relationship("Chatbot", back_populates="characters")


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
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    chatbot_id = Column(Integer, ForeignKey("chatbots.id"), nullable=False)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    introduction = Column(Text)  # Opening scenario text
    location = Column(String(200))
    initial_state = Column(JSON, default=dict)  # Initial world state
    active_characters = Column(JSON, default=list)  # Character names present (empty = dynamic selection)
    character_pool = Column(String(50), default="dynamic")  # "dynamic" (all from DB), "all", "ua_students", "pro_heroes", "villains", "custom"
    custom_character_list = Column(Text)  # Comma-separated list for custom pool
    max_characters = Column(Integer, default=0)  # 0 = no limit (use all)
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    user = relationship("User", back_populates="scenarios")
    chatbot = relationship("Chatbot", back_populates="scenarios")
    sessions = relationship("Session", back_populates="scenario", cascade="all, delete-orphan")


class CharacterMemory(Base):
    """Per-character memories — what each NPC has observed/learned."""
    __tablename__ = "character_memories"

    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=False)
    character_name = Column(String(100), nullable=False)
    content = Column(Text, nullable=False)
    importance = Column(Float, default=0.5)  # 0.0 to 1.0
    in_universe_time = Column(String(50))  # When this memory was formed
    memory_type = Column(String(50), default="observation")  # observation, secret, relationship, event
    created_at = Column(DateTime, server_default=func.now())

    session = relationship("Session", back_populates="character_memories")


class GlobalFact(Base):
    """Global facts about the world state — things that are objectively true."""
    __tablename__ = "global_facts"

    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=False)
    content = Column(Text, nullable=False)
    importance = Column(Float, default=0.7)
    in_universe_time = Column(String(50))
    created_at = Column(DateTime, server_default=func.now())


class EmailVerificationToken(Base):
    """Email verification tokens for new user registrations."""
    __tablename__ = "email_verification_tokens"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    token = Column(String(255), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())


class PasswordResetToken(Base):
    """Password reset tokens for forgotten password recovery."""
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    token = Column(String(255), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())


class AuditLog(Base):
    """Audit log for tracking admin actions and security events."""
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)  # Nullable for system events
    action = Column(String(100), nullable=False)  # e.g., "user_created", "user_deleted", "role_changed"
    target_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)  # User affected by the action
    details = Column(JSON, default=dict)  # Additional context about the action
    ip_address = Column(String(45))  # IPv4 or IPv6 address
    user_agent = Column(String(500))  # Browser/client info
    created_at = Column(DateTime, server_default=func.now(), index=True)


class TokenBlacklist(Base):
    """Blacklisted JWT tokens that have been revoked."""
    __tablename__ = "token_blacklist"

    id = Column(Integer, primary_key=True)
    token_jti = Column(String(255), unique=True, nullable=False, index=True)  # JWT ID (jti claim)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    token_type = Column(String(10), default="access")  # "access" or "refresh"
    revoked_at = Column(DateTime, server_default=func.now())
    expires_at = Column(DateTime, nullable=False)  # When the token would have expired


class TokenUsage(Base):
    """Track LLM token usage per user, session, and model."""
    __tablename__ = "token_usage"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=True, index=True)
    chatbot_id = Column(Integer, ForeignKey("chatbots.id"), nullable=True)
    model = Column(String(200), nullable=False, index=True)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    cost_usd = Column(Float, default=0.0)  # Estimated cost in USD
    action_type = Column(String(50))  # narration, memory_extraction, embedding, etc.
    created_at = Column(DateTime, server_default=func.now(), index=True)


class CustomModel(Base):
    """Custom OpenRouter models added by admins."""
    __tablename__ = "custom_models"

    id = Column(Integer, primary_key=True)
    model_id = Column(String(200), unique=True, nullable=False, index=True)  # e.g., "openrouter/google/gemini-pro"
    name = Column(String(200), nullable=False)
    provider = Column(String(100), nullable=False)
    description = Column(Text)
    is_free = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
