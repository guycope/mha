"""MHA RP Chatbot - Pydantic schemas with validation"""
from pydantic import BaseModel, Field, EmailStr, validator
from typing import Optional, List, Dict, Any
from datetime import datetime
import re


# User schemas
class UserCreate(BaseModel):
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=50, pattern=r'^[a-zA-Z0-9_-]+$')
    password: str = Field(..., min_length=8, max_length=100)
    
    @validator('password')
    def validate_password_strength(cls, v):
        if not re.search(r'[A-Z]', v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not re.search(r'[a-z]', v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not re.search(r'\d', v):
            raise ValueError('Password must contain at least one digit')
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', v):
            raise ValueError('Password must contain at least one special character')
        return v


class UserLogin(BaseModel):
    email: EmailStr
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
    email: Optional[EmailStr] = None
    username: Optional[str] = Field(None, min_length=3, max_length=50, pattern=r'^[a-zA-Z0-9_-]+$')
    password: Optional[str] = Field(None, min_length=8, max_length=100)
    role: Optional[str] = None
    tier: Optional[str] = None
    is_active: Optional[bool] = None
    
    @validator('role')
    def validate_role(cls, v):
        if v is not None and v not in ['user', 'admin']:
            raise ValueError('Role must be either "user" or "admin"')
        return v
    
    @validator('tier')
    def validate_tier(cls, v):
        valid_tiers = ['free_basic', 'free_premium', 'paid_tier1', 'paid_tier2', 'paid_tier3']
        if v is not None and v not in valid_tiers:
            raise ValueError(f'Tier must be one of: {", ".join(valid_tiers)}')
        return v
    
    @validator('password')
    def validate_password_strength(cls, v):
        if v is None:
            return v
        if not re.search(r'[A-Z]', v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not re.search(r'[a-z]', v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not re.search(r'\d', v):
            raise ValueError('Password must contain at least one digit')
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', v):
            raise ValueError('Password must contain at least one special character')
        return v


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# Global Settings schemas
class GlobalSettingsUpdate(BaseModel):
    general_prompt: Optional[str] = Field(None, max_length=10000)
    content_guidelines_sfw: Optional[str] = Field(None, max_length=10000)
    content_guidelines_nsfw: Optional[str] = Field(None, max_length=10000)
    content_mode: Optional[str] = "sfw"
    
    @validator('content_mode')
    def validate_content_mode(cls, v):
        if v not in ['sfw', 'nsfw']:
            raise ValueError('Content mode must be either "sfw" or "nsfw"')
        return v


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
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=2000)
    icon: Optional[str] = Field("🤖", max_length=100)
    theme_color: Optional[str] = Field("#667eea", max_length=50, pattern=r'^#[0-9A-Fa-f]{6}$')
    system_prompt: Optional[str] = Field(None, max_length=10000)


class ChatbotResponse(ChatbotCreate):
    id: int
    is_active: bool = True
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Prompt schemas
class PromptCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    content: str = Field(..., min_length=1, max_length=50000)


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
    user_id: Optional[int] = None  # Will be set from authenticated user if not provided
    chatbot_id: int
    name: str = Field(..., min_length=1, max_length=100)
    hero_name: Optional[str] = Field(None, max_length=100)
    quirk: Optional[str] = Field(None, max_length=200)
    quirk_description: Optional[str] = Field(None, max_length=2000)
    quirk_positives: Optional[str] = Field(None, max_length=2000)
    quirk_negatives: Optional[str] = Field(None, max_length=2000)
    age: Optional[int] = Field(None, ge=1, le=999)
    gender: Optional[str] = Field(None, max_length=50)
    national_origin: Optional[str] = Field(None, max_length=100)
    appearance: Optional[str] = Field(None, max_length=5000)
    background: Optional[str] = Field(None, max_length=10000)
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
    user_id: Optional[int] = None  # Will be set from authenticated user if not provided
    chatbot_id: int
    player_id: int
    scenario_id: Optional[int] = None
    title: Optional[str] = Field("New Adventure", max_length=200)
    difficulty_level: Optional[int] = Field(5, ge=1, le=10)  # 1-10 scale, default 5 (Normal)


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
    difficulty_level: int = 5
    created_at: datetime

    class Config:
        from_attributes = True


# Message schemas
class MessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)
    action_type: Optional[str] = "speak"  # speak, act, think, ooc
    
    @validator('action_type')
    def validate_action_type(cls, v):
        valid_types = ['speak', 'act', 'think', 'ooc']
        if v not in valid_types:
            raise ValueError(f'Action type must be one of: {", ".join(valid_types)}')
        return v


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
    message: str = Field(..., min_length=1, max_length=10000)
    action_type: str = "speak"  # speak, act, think, ooc, examine
    model: Optional[str] = Field(None, max_length=200)  # Optional model override
    nudge: Optional[str] = Field(None, max_length=2000)  # Clarification text for nudge/resubmit
    
    @validator('action_type')
    def validate_action_type(cls, v):
        valid_types = ['speak', 'act', 'think', 'ooc', 'examine']
        if v not in valid_types:
            raise ValueError(f'Action type must be one of: {", ".join(valid_types)}')
        return v


class ChatResponse(BaseModel):
    response: str
    character_name: Optional[str] = None
    role: str
    world_state_update: Optional[Dict[str, Any]] = None
    memory_stored: bool = False


# Character schemas
class CharacterCreate(BaseModel):
    chatbot_id: int
    name: str = Field(..., min_length=1, max_length=100)
    hero_name: Optional[str] = Field(None, max_length=100)
    quirk: Optional[str] = Field(None, max_length=200)
    personality: Optional[str] = Field(None, max_length=5000)
    background: Optional[str] = Field(None, max_length=10000)
    speech_patterns: Optional[str] = Field(None, max_length=5000)


class CharacterResponse(CharacterCreate):
    id: int
    current_state: Dict[str, Any] = {}
    is_active: bool = True

    class Config:
        from_attributes = True


# Scenario schemas
class ScenarioCreate(BaseModel):
    user_id: Optional[int] = None  # Will be set from authenticated user if not provided
    chatbot_id: int
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=5000)
    introduction: Optional[str] = Field(None, max_length=10000)
    location: Optional[str] = Field(None, max_length=200)
    initial_state: Optional[Dict[str, Any]] = {}
    active_characters: Optional[List[str]] = []
    character_pool: Optional[str] = "dynamic"  # "dynamic" (all from DB), "all", "ua_students", "pro_heroes", "villains", "custom"
    custom_character_list: Optional[str] = Field(None, max_length=5000)
    max_characters: Optional[int] = Field(0, ge=0, le=100)  # 0 = no limit
    is_default: Optional[bool] = False
    
    @validator('character_pool')
    def validate_character_pool(cls, v):
        valid_pools = ['dynamic', 'all', 'ua_students', 'pro_heroes', 'villains', 'custom']
        if v not in valid_pools:
            raise ValueError(f'Character pool must be one of: {", ".join(valid_pools)}')
        return v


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
    new_content: Optional[str] = Field(None, min_length=1, max_length=10000)  # For edit action
    model: Optional[str] = Field(None, max_length=200)  # Optional model override
    
    @validator('action')
    def validate_action(cls, v):
        valid_actions = ['resubmit', 'edit', 'delete']
        if v not in valid_actions:
            raise ValueError(f'Action must be one of: {", ".join(valid_actions)}')
        return v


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
