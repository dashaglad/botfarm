from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.db import engine, Base
from app.models.user import User
from app.api.users import router as users_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()

app = FastAPI(lifespan=lifespan)
app.include_router(users_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
