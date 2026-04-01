from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


class UserRepository:
    @staticmethod
    async def create(db: AsyncSession, data: dict) -> User:
        user = User(**data)
        db.add(user)
        await db.flush()
        return user

    @staticmethod
    async def get_by_login(db: AsyncSession, login: str) -> User | None:
        result = await db.execute(select(User).where(User.login == login))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_all(db: AsyncSession) -> list[User]:
        result = await db.execute(select(User).order_by(User.created_at.asc()))
        return list(result.scalars().all())

    @staticmethod
    async def lock_first_available(db: AsyncSession, lock_at: datetime) -> User | None:
        result = await db.execute(
            select(User)
            .where(User.locktime.is_(None))
            .order_by(User.created_at.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        user = result.scalar_one_or_none()
        if user is None:
            return None
        user.locktime = lock_at
        await db.flush()
        return user

    @staticmethod
    async def free_all(db: AsyncSession) -> int:
        result = await db.execute(update(User).values(locktime=None))
        return int(result.rowcount or 0)
