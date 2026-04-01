from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.schemas.user import UserCreateRequest, UserResponse
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])


@router.post("/", response_model=UserResponse)
async def create_user(
    data: UserCreateRequest,
    db: AsyncSession = Depends(get_db),
):
    return await UserService.create_user(db, data)


@router.get("/", response_model=list[UserResponse])
async def get_users(
    db: AsyncSession = Depends(get_db),
):
    return await UserService.get_users(db)


@router.post("/lock", response_model=UserResponse)
async def lock_user(
    db: AsyncSession = Depends(get_db),
):
    return await UserService.lock_user(db)


@router.post("/free")
async def free_users(
    db: AsyncSession = Depends(get_db),
):
    return await UserService.free_users(db)
