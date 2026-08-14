"""MHA RP Chatbot - Model Router"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Dict, Optional
from pydantic import BaseModel, Field
from app.auth import get_current_user, is_admin
from app.models import User, CustomModel
from app.database import get_db

router = APIRouter(prefix="/api/models", tags=["models"])


class ModelInfo(BaseModel):
    id: str
    name: str
    provider: str
    description: str
    is_free: bool = False


class CustomModelCreate(BaseModel):
    model_id: str = Field(..., description="Full OpenRouter model ID (e.g., 'openrouter/google/gemini-pro')")
    name: str = Field(..., min_length=1, max_length=200)
    provider: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=2000)
    is_free: bool = False


class CustomModelUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    provider: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=2000)
    is_free: Optional[bool] = None
    is_active: Optional[bool] = None


class CustomModelResponse(BaseModel):
    id: int
    model_id: str
    name: str
    provider: str
    description: Optional[str]
    is_free: bool
    is_active: bool
    created_at: str
    updated_at: Optional[str]

    class Config:
        from_attributes = True


AVAILABLE_MODELS = [
    {
        "id": "openrouter/cognitivecomputations/dolphin-mistral-24b-venice-edition",
        "name": "Dolphin Mistral 24B",
        "provider": "Cognitive Computations",
        "description": "Uncensored, creative model for unrestricted RP",
        "is_free": False,
    },
    {
        "id": "openrouter/deepseek/deepseek-v4-flash",
        "name": "DeepSeek V4 Flash",
        "provider": "DeepSeek",
        "description": "Fast and efficient DeepSeek model",
        "is_free": False,
    },
    {
        "id": "openrouter/deepseek/deepseek-v4-pro",
        "name": "DeepSeek V4 Pro",
        "provider": "DeepSeek",
        "description": "Advanced reasoning and creative capabilities",
        "is_free": False,
    },
    {
        "id": "openrouter/google/gemini-3-flash-preview",
        "name": "Gemini 3 Flash",
        "provider": "Google",
        "description": "Fast and efficient with good reasoning",
        "is_free": False,
    },
    {
        "id": "openrouter/google/gemma-4-26b-a4b-it",
        "name": "Gemma 4 26B A4B IT",
        "provider": "Google",
        "description": "Compact efficient model with mixture-of-experts architecture",
        "is_free": False,
    },
    {
        "id": "openrouter/google/gemma-4-31b-it:free",
        "name": "Gemma 4 31B (Free)",
        "provider": "Google",
        "description": "Fast, efficient model for general RP (free tier)",
        "is_free": True,
    },
    {
        "id": "openrouter/google/gemma-4-31b-it",
        "name": "Gemma 4 31B IT",
        "provider": "Google",
        "description": "Full precision Gemma 4 31B for high quality RP",
        "is_free": False,
    },
    {
        "id": "openrouter/inclusionai/ling-3.0-flash:free",
        "name": "Ling 3.0 Flash",
        "provider": "InclusionAI",
        "description": "Fast and free model for quick responses",
        "is_free": True,
    },
    {
        "id": "openrouter/xiaomi/mimo-v2.5",
        "name": "MiMo V2.5",
        "provider": "Xiaomi",
        "description": "Advanced reasoning and agentic capabilities",
        "is_free": False,
    },
    {
        "id": "openrouter/mistralai/mistral-nemo",
        "name": "Mistral Nemo",
        "provider": "Mistral AI",
        "description": "Balanced performance for creative writing",
        "is_free": False,
    },
    {
        "id": "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free",
        "name": "Nemotron Ultra 550B",
        "provider": "NVIDIA",
        "description": "Large, powerful model for complex scenarios",
        "is_free": True,
    },
]


@router.get("/", response_model=List[ModelInfo])
async def list_models(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get list of available models (hardcoded + custom)."""
    # Start with hardcoded models
    models = [ModelInfo(**model) for model in AVAILABLE_MODELS]
    
    # Add custom models from database
    result = await db.execute(
        select(CustomModel).where(CustomModel.is_active == True)
    )
    custom_models = result.scalars().all()
    
    for custom_model in custom_models:
        models.append(ModelInfo(
            id=custom_model.model_id,
            name=custom_model.name,
            provider=custom_model.provider,
            description=custom_model.description or "",
            is_free=custom_model.is_free,
        ))
    
    return models


@router.get("/custom", response_model=List[CustomModelResponse])
async def list_custom_models(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get list of custom models (admin only)."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    result = await db.execute(
        select(CustomModel).order_by(CustomModel.created_at.desc())
    )
    custom_models = result.scalars().all()
    
    return [
        CustomModelResponse(
            id=model.id,
            model_id=model.model_id,
            name=model.name,
            provider=model.provider,
            description=model.description,
            is_free=model.is_free,
            is_active=model.is_active,
            created_at=model.created_at.isoformat() if model.created_at else "",
            updated_at=model.updated_at.isoformat() if model.updated_at else None,
        )
        for model in custom_models
    ]


@router.post("/custom", response_model=CustomModelResponse)
async def create_custom_model(
    model_data: CustomModelCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new custom model (admin only)."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    # Check if model_id already exists
    result = await db.execute(
        select(CustomModel).where(CustomModel.model_id == model_data.model_id)
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Model ID already exists")
    
    # Create new custom model
    custom_model = CustomModel(
        model_id=model_data.model_id,
        name=model_data.name,
        provider=model_data.provider,
        description=model_data.description,
        is_free=model_data.is_free,
        created_by=current_user.id,
    )
    db.add(custom_model)
    await db.commit()
    await db.refresh(custom_model)
    
    return CustomModelResponse(
        id=custom_model.id,
        model_id=custom_model.model_id,
        name=custom_model.name,
        provider=custom_model.provider,
        description=custom_model.description,
        is_free=custom_model.is_free,
        is_active=custom_model.is_active,
        created_at=custom_model.created_at.isoformat() if custom_model.created_at else "",
        updated_at=custom_model.updated_at.isoformat() if custom_model.updated_at else None,
    )


@router.put("/custom/{model_id}", response_model=CustomModelResponse)
async def update_custom_model(
    model_id: int,
    model_data: CustomModelUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a custom model (admin only)."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    result = await db.execute(
        select(CustomModel).where(CustomModel.id == model_id)
    )
    custom_model = result.scalar_one_or_none()
    if not custom_model:
        raise HTTPException(status_code=404, detail="Custom model not found")
    
    # Update fields
    if model_data.name is not None:
        custom_model.name = model_data.name
    if model_data.provider is not None:
        custom_model.provider = model_data.provider
    if model_data.description is not None:
        custom_model.description = model_data.description
    if model_data.is_free is not None:
        custom_model.is_free = model_data.is_free
    if model_data.is_active is not None:
        custom_model.is_active = model_data.is_active
    
    await db.commit()
    await db.refresh(custom_model)
    
    return CustomModelResponse(
        id=custom_model.id,
        model_id=custom_model.model_id,
        name=custom_model.name,
        provider=custom_model.provider,
        description=custom_model.description,
        is_free=custom_model.is_free,
        is_active=custom_model.is_active,
        created_at=custom_model.created_at.isoformat() if custom_model.created_at else "",
        updated_at=custom_model.updated_at.isoformat() if custom_model.updated_at else None,
    )


@router.delete("/custom/{model_id}")
async def delete_custom_model(
    model_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a custom model (admin only)."""
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Admin access required")
    
    result = await db.execute(
        select(CustomModel).where(CustomModel.id == model_id)
    )
    custom_model = result.scalar_one_or_none()
    if not custom_model:
        raise HTTPException(status_code=404, detail="Custom model not found")
    
    await db.delete(custom_model)
    await db.commit()
    
    return {"detail": "Custom model deleted successfully"}


@router.get("/{model_id}")
async def get_model(model_id: str, current_user: User = Depends(get_current_user)):
    """Get model details by ID."""
    for model in AVAILABLE_MODELS:
        if model["id"] == model_id:
            return model
    return {"error": "Model not found"}
