"""MHA RP Chatbot - Pydantic schemas"""
from pydantic import BaseModel, Field, EmailStr
from typing import Optional, List, Dict, Any
from datetime import datetime


# User schemas
class UserCreate(BaseModel):
    email: str
    username: str
    password: str


class UserLogin(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    id: int
    email: str
    username: str
    role: str = "user"
    tier: str = "free_basic"
    is_active: bool = True
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class UserUpdate(BaseModel):
    email: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    role: Optional[str] = None
    tier: Optional[str] = None
    is_active: Optional[bool] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# Global Settings schemas
class GlobalSettingsUpdate(BaseModel):
    general_prompt: Optional[str] = None
    content_guidelines_sfw: Optional[str] = None
    content_guidelines_nsfw: Optional[str] = None
    content_mode: Optional[str] = "sfw"


class GlobalSettingsResponse(BaseModel):
    id: int
    general_prompt: str = ""
    content_guidelines_sfw: str = ""
    content_guidelines_nsfw: str = ""
    content_mode: str = "sfw"
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# Chatbot schemas
class ChatbotCreate(BaseModel):
    name: str
    description: Optional[str] = None
    icon: Optional[str] = "🤖"
    theme_color: Optional[str] = "#667eea"
    system_prompt: Optional[str] = None


class ChatbotResponse(ChatbotCreate):
    id: int
    is_active: bool = True
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Prompt schemas
class PromptCreate(BaseModel):
    name: str
    content: str


class PromptResponse(BaseModel):
    id: int
    chatbot_id: int
    name: str
    content: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Player schemas
class PlayerCreate(BaseModel):
    user_id: int
    chatbot_id: int
    name: str
    hero_name: Optional[str] = None
    quirk: Optional[str] = None
    quirk_description: Optional[str] = None
    quirk_positives: Optional[str] = None
    quirk_negatives: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    national_origin: Optional[str] = None
    appearance: Optional[str] = None
    background: Optional[str] = None
    is_default: Optional[bool] = False


class PlayerResponse(PlayerCreate):
    id: int
    stats: Dict[str, Any] = {}
    inventory: List[str] = []
    relationships: Dict[str, float] = {}
    created_at: datetime

    class Config:
        from_attributes = True


# Session schemas
class SessionCreate(BaseModel):
    user_id: int
    chatbot_id: int
    player_id: int
    scenario_id: Optional[int] = None
    title: Optional[str] = "New Adventure"


class SessionResponse(BaseModel):
    id: int
    user_id: int
    chatbot_id: int
    player_id: int
    scenario_id: Optional[int] = None
    title: str
    current_location: Optional[str]
    current_arc: Optional[str]
    world_state: Dict[str, Any] = {}
    in_universe_time: Optional[str] = None
    active_quests: List[str] = []
    created_at: datetime

    class Config:
        from_attributes = True
        from_attributes = True


# Message schemas
class MessageCreate(BaseModel):
    content: str
    action_type: Optional[str] = "speak"  # speak, act, think, ooc


class MessageResponse(BaseModel):
    id: int
    session_id: int
    role: str
    character_name: Optional[str]
    content: str
    created_at: datetime

    class Config:
        from_attributes = True


# Chat schemas
class ChatRequest(BaseModel):
    message: str
    action_type: str = "speak"  # speak, act, think, ooc, examine
    model: Optional[str] = None  # Optional model override
    nudge: Optional[str] = None  # Clarification text for nudge/resubmit


class ChatResponse(BaseModel):
    response: str
    character_name: Optional[str] = None
    role: str
    world_state_update: Optional[Dict[str, Any]] = None
    memory_stored: bool = False


# Character schemas
class CharacterCreate(BaseModel):
    chatbot_id: int
    name: str
    hero_name: Optional[str] = None
    quirk: Optional[str] = None
    personality: Optional[str] = None
    background: Optional[str] = None
    speech_patterns: Optional[str] = None


class CharacterResponse(CharacterCreate):
    id: int
    current_state: Dict[str, Any] = {}
    is_active: bool = True

    class Config:
        from_attributes = True


# Scenario schemas
class ScenarioCreate(BaseModel):
    user_id: int
    chatbot_id: int
    name: str
    description: Optional[str] = None
    introduction: Optional[str] = None
    location: Optional[str] = None
    initial_state: Optional[Dict[str, Any]] = {}
    active_characters: Optional[List[str]] = []
    character_pool: Optional[str] = "dynamic"  # "dynamic" (all from DB), "all", "ua_students", "pro_heroes", "villains", "custom"
    custom_character_list: Optional[str] = None
    max_characters: Optional[int] = 0  # 0 = no limit
    is_default: Optional[bool] = False


class ScenarioResponse(ScenarioCreate):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Message action schemas (for re-submit, edit, delete)
class MessageActionRequest(BaseModel):
    """Request to re-submit, edit, or delete a message and get a new response."""
    action: str  # "resubmit", "edit", "delete"
    message_id: int
    new_content: Optional[str] = None  # For edit action
    model: Optional[str] = None  # Optional model override


# Character Memory schemas
class CharacterMemoryResponse(BaseModel):
    id: int
    session_id: int
    character_name: str
    content: str
    importance: float = 0.5
    in_universe_time: Optional[str] = None
    memory_type: str = "observation"
    created_at: datetime

    class Config:
        from_attributes = True


class GlobalFactResponse(BaseModel):
    id: int
    session_id: int
    content: str
    importance: float = 0.7
    in_universe_time: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# Time advance schemas
class TimeAdvanceRequest(BaseModel):
    """Request to advance in-universe time."""
    amount: str  # e.g., "30 minutes", "2 hours", "1 day", "1 week"


class MemoryExtractionResult(BaseModel):
    """Result of memory extraction from an LLM response."""
    character_observations: Dict[str, List[str]] = {}  # character_name -> list of observations
    global_facts: List[str] = []
    time_advance: Optional[str] = None  # Only if player explicitly advances time
