"""MHA RP Chatbot - Model Router"""
from fastapi import APIRouter, Depends
from typing import List, Dict
from pydantic import BaseModel
from app.auth import get_current_user
from app.models import User

router = APIRouter(prefix="/api/models", tags=["models"])


class ModelInfo(BaseModel):
    id: str
    name: str
    provider: str
    description: str
    is_free: bool = False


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
async def list_models(current_user: User = Depends(get_current_user)):
    """Get list of available models."""
    return [ModelInfo(**model) for model in AVAILABLE_MODELS]


@router.get("/{model_id}")
async def get_model(model_id: str, current_user: User = Depends(get_current_user)):
    """Get model details by ID."""
    for model in AVAILABLE_MODELS:
        if model["id"] == model_id:
            return model
    return {"error": "Model not found"}
