"""MHA RP Chatbot - Scenarios Router"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from typing import List
from app.database import get_db
from app.schemas import ScenarioCreate, ScenarioResponse
from app.models import Scenario, User
from app.auth import get_current_user, check_tier_limit, is_admin

router = APIRouter(prefix="/api/scenarios", tags=["scenarios"])


@router.post("/", response_model=ScenarioResponse)
async def create_scenario(
    scenario_data: ScenarioCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new scenario."""
    # Set user_id from authenticated user if not provided
    user_id = scenario_data.user_id if scenario_data.user_id is not None else current_user.id
    
    # Ensure user_id matches current user (or admin can create for anyone)
    if not is_admin(current_user) and user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Cannot create scenarios for other users")
    
    # Check tier limit
    await check_tier_limit(db, current_user, "scenario")
    
    # If this is marked as default, unset any existing default for this user+chatbot
    if scenario_data.is_default:
        await db.execute(
            update(Scenario)
            .where(Scenario.user_id == user_id, Scenario.chatbot_id == scenario_data.chatbot_id)
            .values(is_default=False)
        )
    
    scenario = Scenario(
        user_id=user_id,
        chatbot_id=scenario_data.chatbot_id,
        name=scenario_data.name,
        description=scenario_data.description,
        introduction=scenario_data.introduction,
        location=scenario_data.location,
        initial_state=scenario_data.initial_state,
        active_characters=scenario_data.active_characters,
        character_pool=scenario_data.character_pool,
        custom_character_list=scenario_data.custom_character_list,
        max_characters=scenario_data.max_characters,
        is_default=scenario_data.is_default,
    )
    db.add(scenario)
    await db.commit()
    await db.refresh(scenario)
    return scenario


@router.get("/", response_model=List[ScenarioResponse])
async def list_scenarios(
    chatbot_id: int = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List scenarios for the current user (admin can see all)."""
    query = select(Scenario)
    if not is_admin(current_user):
        query = query.where(Scenario.user_id == current_user.id)
    if chatbot_id is not None:
        query = query.where(Scenario.chatbot_id == chatbot_id)
    query = query.order_by(Scenario.created_at.desc())
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/default", response_model=ScenarioResponse)
async def get_default_scenario(
    chatbot_id: int = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the default scenario for the current user."""
    query = select(Scenario).where(Scenario.is_default == True, Scenario.user_id == current_user.id)
    if chatbot_id is not None:
        query = query.where(Scenario.chatbot_id == chatbot_id)
    result = await db.execute(query)
    scenario = result.scalar_one_or_none()
    
    # If no default, return the most recently created scenario for this user
    if not scenario:
        query = select(Scenario).where(Scenario.user_id == current_user.id)
        if chatbot_id is not None:
            query = query.where(Scenario.chatbot_id == chatbot_id)
        query = query.order_by(Scenario.created_at.desc()).limit(1)
        result = await db.execute(query)
        scenario = result.scalar_one_or_none()
    
    if not scenario:
        raise HTTPException(status_code=404, detail="No scenarios found")
    
    return scenario


@router.get("/{scenario_id}", response_model=ScenarioResponse)
async def get_scenario(
    scenario_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a scenario by ID."""
    query = select(Scenario).where(Scenario.id == scenario_id)
    if not is_admin(current_user):
        query = query.where(Scenario.user_id == current_user.id)
    result = await db.execute(query)
    scenario = result.scalar_one_or_none()
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return scenario


@router.put("/{scenario_id}", response_model=ScenarioResponse)
async def update_scenario(
    scenario_id: int,
    scenario_data: ScenarioCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a scenario."""
    query = select(Scenario).where(Scenario.id == scenario_id)
    if not is_admin(current_user):
        query = query.where(Scenario.user_id == current_user.id)
    result = await db.execute(query)
    scenario = result.scalar_one_or_none()
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")
    
    # If this is marked as default, unset any existing default for this user+chatbot
    if scenario_data.is_default:
        await db.execute(
            update(Scenario)
            .where(Scenario.user_id == scenario.user_id, Scenario.chatbot_id == scenario.chatbot_id)
            .values(is_default=False)
        )
    
    # Update fields
    scenario.name = scenario_data.name
    scenario.description = scenario_data.description
    scenario.introduction = scenario_data.introduction
    scenario.location = scenario_data.location
    scenario.initial_state = scenario_data.initial_state
    scenario.active_characters = scenario_data.active_characters
    scenario.character_pool = scenario_data.character_pool
    scenario.custom_character_list = scenario_data.custom_character_list
    scenario.max_characters = scenario_data.max_characters
    scenario.is_default = scenario_data.is_default
    
    await db.commit()
    await db.refresh(scenario)
    return scenario


@router.put("/{scenario_id}/set-default", response_model=ScenarioResponse)
async def set_default_scenario(
    scenario_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Set a scenario as the default."""
    query = select(Scenario).where(Scenario.id == scenario_id)
    if not is_admin(current_user):
        query = query.where(Scenario.user_id == current_user.id)
    result = await db.execute(query)
    scenario = result.scalar_one_or_none()
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")
    
    # Unset defaults for this user+chatbot
    await db.execute(
        update(Scenario)
        .where(Scenario.user_id == scenario.user_id, Scenario.chatbot_id == scenario.chatbot_id)
        .values(is_default=False)
    )
    
    scenario.is_default = True
    await db.commit()
    await db.refresh(scenario)
    return scenario


@router.delete("/{scenario_id}")
async def delete_scenario(
    scenario_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a scenario."""
    query = select(Scenario).where(Scenario.id == scenario_id)
    if not is_admin(current_user):
        query = query.where(Scenario.user_id == current_user.id)
    result = await db.execute(query)
    scenario = result.scalar_one_or_none()
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")
    
    await db.delete(scenario)
    await db.commit()
    return {"message": "Scenario deleted"}
