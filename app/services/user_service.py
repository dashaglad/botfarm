from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.user_repository import UserRepository
from app.schemas.user import UserCreateRequest, UserResponse
from app.utils.security import hash_password


class UserService:
    @staticmethod
    async def create_user(db: AsyncSession, data: UserCreateRequest) -> UserResponse:
        existing_user = await UserRepository.get_by_login(db, data.login)
        if existing_user:
            raise HTTPException(status_code=409, detail="User already exists")

        payload = data.model_dump()
        payload["password"] = hash_password(payload["password"])

        user = await UserRepository.create(db, payload)
        await db.commit()
        await db.refresh(user)
        return UserResponse.model_validate(user)

    @staticmethod
    async def get_users(db: AsyncSession) -> list[UserResponse]:
        users = await UserRepository.get_all(db)
        return [UserResponse.model_validate(user) for user in users]

    @staticmethod
    async def lock_user(db: AsyncSession) -> UserResponse:
        lock_at = datetime.now(timezone.utc)
        user = await UserRepository.lock_first_available(db, lock_at=lock_at)
        if user is None:
            raise HTTPException(status_code=409, detail="No free users available")

        await db.commit()
        await db.refresh(user)
        return UserResponse.model_validate(user)

    @staticmethod
    async def free_users(db: AsyncSession) -> dict[str, int]:
        freed = await UserRepository.free_all(db)
        await db.commit()
        return {"freed": freed}
