"""MHA RP Chatbot - Token Usage Tracking Service"""
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from app.models import TokenUsage, User
from app.auth import is_admin


# Model pricing per 1M tokens (input/output) in USD
# These are approximate prices - update as needed
MODEL_PRICING = {
    "openrouter/cognitivecomputations/dolphin-mistral-24b-venice-edition": {"input": 0.50, "output": 1.50},
    "openrouter/deepseek/deepseek-v4-flash": {"input": 0.10, "output": 0.30},
    "openrouter/deepseek/deepseek-v4-pro": {"input": 0.50, "output": 1.50},
    "openrouter/google/gemini-3-flash-preview": {"input": 0.20, "output": 0.60},
    "openrouter/google/gemma-4-26b-a4b-it": {"input": 0.15, "output": 0.45},
    "openrouter/google/gemma-4-31b-it:free": {"input": 0.0, "output": 0.0},
    "openrouter/google/gemma-4-31b-it": {"input": 0.30, "output": 0.90},
    "openrouter/inclusionai/ling-3.0-flash:free": {"input": 0.0, "output": 0.0},
    "openrouter/xiaomi/mimo-v2.5": {"input": 0.25, "output": 0.75},
    "openrouter/mistralai/mistral-nemo": {"input": 0.20, "output": 0.60},
    "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free": {"input": 0.0, "output": 0.0},
}


def calculate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Calculate the cost of an LLM call based on model pricing."""
    pricing = MODEL_PRICING.get(model, {"input": 0.50, "output": 1.50})  # Default pricing
    input_cost = (prompt_tokens / 1_000_000) * pricing["input"]
    output_cost = (completion_tokens / 1_000_000) * pricing["output"]
    return input_cost + output_cost


async def track_token_usage(
    db: AsyncSession,
    user_id: int,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    session_id: Optional[int] = None,
    chatbot_id: Optional[int] = None,
    action_type: Optional[str] = None,
) -> None:
    """Track token usage for a single LLM call."""
    total_tokens = prompt_tokens + completion_tokens
    cost_usd = calculate_cost(model, prompt_tokens, completion_tokens)
    
    usage = TokenUsage(
        user_id=user_id,
        session_id=session_id,
        chatbot_id=chatbot_id,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        cost_usd=cost_usd,
        action_type=action_type,
    )
    db.add(usage)
    await db.commit()


async def get_user_usage_summary(
    db: AsyncSession,
    user_id: int,
    days: int = 30,
) -> Dict[str, Any]:
    """Get token usage summary for a user over a time period."""
    start_date = datetime.utcnow() - timedelta(days=days)
    
    # Total usage
    result = await db.execute(
        select(
            func.sum(TokenUsage.prompt_tokens).label("total_prompt_tokens"),
            func.sum(TokenUsage.completion_tokens).label("total_completion_tokens"),
            func.sum(TokenUsage.total_tokens).label("total_tokens"),
            func.sum(TokenUsage.cost_usd).label("total_cost"),
            func.count(TokenUsage.id).label("total_calls"),
        ).where(
            and_(
                TokenUsage.user_id == user_id,
                TokenUsage.created_at >= start_date,
            )
        )
    )
    totals = result.one()
    
    # Usage by model
    result = await db.execute(
        select(
            TokenUsage.model,
            func.sum(TokenUsage.total_tokens).label("tokens"),
            func.sum(TokenUsage.cost_usd).label("cost"),
            func.count(TokenUsage.id).label("calls"),
        ).where(
            and_(
                TokenUsage.user_id == user_id,
                TokenUsage.created_at >= start_date,
            )
        ).group_by(TokenUsage.model)
    )
    by_model = [{"model": row[0], "tokens": row[1] or 0, "cost": row[2] or 0.0, "calls": row[3]} for row in result.all()]
    
    # Daily usage
    result = await db.execute(
        select(
            func.date(TokenUsage.created_at).label("date"),
            func.sum(TokenUsage.total_tokens).label("tokens"),
            func.sum(TokenUsage.cost_usd).label("cost"),
        ).where(
            and_(
                TokenUsage.user_id == user_id,
                TokenUsage.created_at >= start_date,
            )
        ).group_by(func.date(TokenUsage.created_at)).order_by(func.date(TokenUsage.created_at))
    )
    daily = [{"date": str(row[0]), "tokens": row[1] or 0, "cost": row[2] or 0.0} for row in result.all()]
    
    return {
        "period_days": days,
        "totals": {
            "prompt_tokens": totals.total_prompt_tokens or 0,
            "completion_tokens": totals.total_completion_tokens or 0,
            "total_tokens": totals.total_tokens or 0,
            "total_cost": totals.total_cost or 0.0,
            "total_calls": totals.total_calls or 0,
        },
        "by_model": by_model,
        "daily": daily,
    }


async def get_session_usage(
    db: AsyncSession,
    session_id: int,
) -> Dict[str, Any]:
    """Get token usage for a specific session."""
    result = await db.execute(
        select(
            func.sum(TokenUsage.prompt_tokens).label("total_prompt_tokens"),
            func.sum(TokenUsage.completion_tokens).label("total_completion_tokens"),
            func.sum(TokenUsage.total_tokens).label("total_tokens"),
            func.sum(TokenUsage.cost_usd).label("total_cost"),
            func.count(TokenUsage.id).label("total_calls"),
        ).where(TokenUsage.session_id == session_id)
    )
    totals = result.one()
    
    # Usage by model in this session
    result = await db.execute(
        select(
            TokenUsage.model,
            func.sum(TokenUsage.total_tokens).label("tokens"),
            func.sum(TokenUsage.cost_usd).label("cost"),
        ).where(TokenUsage.session_id == session_id).group_by(TokenUsage.model)
    )
    by_model = [{"model": row[0], "tokens": row[1] or 0, "cost": row[2] or 0.0} for row in result.all()]
    
    return {
        "session_id": session_id,
        "totals": {
            "prompt_tokens": totals.total_prompt_tokens or 0,
            "completion_tokens": totals.total_completion_tokens or 0,
            "total_tokens": totals.total_tokens or 0,
            "total_cost": totals.total_cost or 0.0,
            "total_calls": totals.total_calls or 0,
        },
        "by_model": by_model,
    }


async def get_all_users_usage_summary(
    db: AsyncSession,
    days: int = 30,
) -> List[Dict[str, Any]]:
    """Get token usage summary for all users (admin only)."""
    start_date = datetime.utcnow() - timedelta(days=days)
    
    result = await db.execute(
        select(
            TokenUsage.user_id,
            User.username,
            User.email,
            func.sum(TokenUsage.total_tokens).label("total_tokens"),
            func.sum(TokenUsage.cost_usd).label("total_cost"),
            func.count(TokenUsage.id).label("total_calls"),
        ).join(User, TokenUsage.user_id == User.id).where(
            TokenUsage.created_at >= start_date
        ).group_by(TokenUsage.user_id, User.username, User.email).order_by(func.sum(TokenUsage.cost_usd).desc())
    )
    
    return [
        {
            "user_id": row.user_id,
            "username": row.username,
            "email": row.email,
            "total_tokens": row.total_tokens or 0,
            "total_cost": row.total_cost or 0.0,
            "total_calls": row.total_calls or 0,
        }
        for row in result.all()
    ]
