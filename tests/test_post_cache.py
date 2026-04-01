import uuid
from datetime import datetime, timezone
from typing import Any

import asyncio
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.db import Base, SessionLocal, engine
from app.main import app
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserCreateRequest
from app.services.user_service import UserService
from app.utils.security import verify_password


def _create_payload(login: str) -> dict[str, str]:
    """Собирает payload для создания пользователя."""
    return {
        "login": login,
        "password": "qwerty123",
        "project_id": str(uuid.uuid4()),
        "env": "stage",
        "domain": "regular",
    }


@pytest.fixture(autouse=True)
def clean_db() -> None:
    """Подготавливает состояние базы перед каждым тестом."""
    async def _clean() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with SessionLocal() as session:
            await session.execute(delete(User))
            await session.commit()

    asyncio.run(_clean())


@pytest.fixture
def client() -> TestClient:
    """Создает HTTP-клиент для тестов."""
    return TestClient(app)


def test_duplicate_login_returns_409(client: TestClient) -> None:
    """Проверяет, что дубликат login возвращает HTTP 409."""
    assert client.post("/users/", json=_create_payload("dup@example.com")).status_code == 200
    second = client.post("/users/", json=_create_payload("dup@example.com"))
    assert second.status_code == 409


def test_create_user_and_get_users(client: TestClient) -> None:
    """Проверяет создание пользователя и его получение в общем списке."""
    create_response = client.post("/users/", json=_create_payload("bot1@example.com"))
    assert create_response.status_code == 200

    user: dict[str, Any] = create_response.json()
    assert user["login"] == "bot1@example.com"
    assert user["locktime"] is None

    list_response = client.get("/users/")
    assert list_response.status_code == 200

    users: list[dict[str, Any]] = list_response.json()
    assert len(users) == 1
    assert users[0]["login"] == "bot1@example.com"


def test_lock_user_sets_locktime(client: TestClient) -> None:
    """Проверяет, что lock выставляет locktime"""
    client.post("/users/", json=_create_payload("bot2@example.com"))

    lock_response = client.post("/users/lock")
    assert lock_response.status_code == 200

    locked: dict[str, Any] = lock_response.json()
    assert locked["login"] == "bot2@example.com"
    assert locked["locktime"] is not None


def test_lock_user_returns_conflict_when_no_users(client: TestClient) -> None:
    """Проверяет, что lock возвращает 409 при отсутствии пользователей."""
    lock_response = client.post("/users/lock")
    assert lock_response.status_code == 409
    assert lock_response.json()["detail"] == "No free users available"


def test_lock_user_returns_conflict_when_all_users_locked(client: TestClient) -> None:
    """Проверяет, что второй lock возвращает 409, когда все заняты."""
    client.post("/users/", json=_create_payload("solo@example.com"))

    assert client.post("/users/lock").status_code == 200

    second = client.post("/users/lock")
    assert second.status_code == 409


def test_lock_user_skips_already_locked_user(client: TestClient) -> None:
    """Проверяет, что последовательные lock отдают разных пользователей."""
    client.post("/users/", json=_create_payload("bot3@example.com"))
    client.post("/users/", json=_create_payload("bot4@example.com"))

    first = client.post("/users/lock")
    second = client.post("/users/lock")

    assert first.status_code == 200
    assert second.status_code == 200

    assert first.json()["login"] == "bot3@example.com"
    assert second.json()["login"] == "bot4@example.com"


def test_free_users_clears_all_locktimes(client: TestClient) -> None:
    """Проверяет, что free сбрасывает locktime у всех пользователей."""
    client.post("/users/", json=_create_payload("bot5@example.com"))
    client.post("/users/", json=_create_payload("bot6@example.com"))

    client.post("/users/lock")
    client.post("/users/lock")

    free_response = client.post("/users/free")
    assert free_response.status_code == 200
    assert free_response.json()["freed"] >= 2

    users_response = client.get("/users/")
    users: list[dict[str, Any]] = users_response.json()
    assert all(user["locktime"] is None for user in users)


@pytest.mark.asyncio
async def test_password_stored_as_bcrypt_hash() -> None:
    """Проверяет, что пароль хранится в базе как bcrypt-хеш."""
    plain = "qwerty123"

    with TestClient(app) as client:
        client.post(
            "/users/",
            json={**_create_payload("hashcheck@example.com"), "password": plain},
        )

    async with SessionLocal() as session:
        result = await session.execute(
            select(User).where(User.login == "hashcheck@example.com")
        )
        user = result.scalar_one()

    assert user.password.startswith("$2")
    assert verify_password(plain, user.password)


@pytest.mark.asyncio
async def test_repository_get_by_login_returns_none() -> None:
    """Проверяет, что репозиторий возвращает None для неизвестного login."""
    async with SessionLocal() as session:
        user = await UserRepository.get_by_login(session, "missing@example.com")
        assert user is None


@pytest.mark.asyncio
async def test_repository_lock_first_available_returns_none() -> None:
    """Проверяет, что lock в репозитории возвращает None без пользователей."""
    async with SessionLocal() as session:
        locked = await UserRepository.lock_first_available(
            session,
            lock_at=datetime.now(timezone.utc),
        )
        assert locked is None


@pytest.mark.asyncio
async def test_service_create_user_duplicate_raises_409() -> None:
    """Проверяет, что сервис возвращает HTTP 409 на дубликат login."""
    payload = UserCreateRequest(
        login="service-dup@example.com",
        password="qwerty123",
        project_id=uuid.uuid4(),
        env="stage",
        domain="regular",
    )

    async with SessionLocal() as session:
        created = await UserService.create_user(session, payload)
        assert created.login == "service-dup@example.com"

    async with SessionLocal() as session:
        with pytest.raises(HTTPException) as exc:
            await UserService.create_user(session, payload)

        assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_service_get_users_and_free_users() -> None:
    """Проверяет работу методов get_users и free_users."""
    payload = UserCreateRequest(
        login="service-list@example.com",
        password="qwerty123",
        project_id=uuid.uuid4(),
        env="stage",
        domain="regular",
    )

    async with SessionLocal() as session:
        await UserService.create_user(session, payload)

    async with SessionLocal() as session:
        users = await UserService.get_users(session)
        assert len(users) == 1

    async with SessionLocal() as session:
        locked = await UserService.lock_user(session)
        assert locked.locktime is not None

    async with SessionLocal() as session:
        result = await UserService.free_users(session)
        assert result["freed"] >= 1