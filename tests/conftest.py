
import os
from collections.abc import Generator
from typing import Iterator

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

load_dotenv()

from app.database import Base, get_db
from app.main import app
from app.models.incident import Incident
from app.models.user import User
from app.core.security import create_access_token
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserCreate
from app.services import investigation_service


TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    raise RuntimeError("TEST_DATABASE_URL is not configured")

database_name = make_url(TEST_DATABASE_URL).database

if database_name != "opslens_test":
    raise RuntimeError(
        "Tests must use the dedicated 'opslens_test' database."
    )


@pytest.fixture(scope="session")
def test_engine() -> Iterator[Engine]:
    engine = create_engine(TEST_DATABASE_URL)

    yield engine

    engine.dispose()


@pytest.fixture(scope="session")
def test_session_factory(
    test_engine: Engine,
) -> sessionmaker[Session]:
    return sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
    )


@pytest.fixture
def db_session(
    test_engine: Engine,
    test_session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    db = test_session_factory()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def client(
    db_session: Session,
    test_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    monkeypatch.setattr(
        investigation_service,
        "SessionLocal",
        test_session_factory,
    )

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def registered_user(db_session: Session) -> User:
    user_data = UserCreate(
        email="test@example.com",
        password="test-password-123",
    )

    return UserRepository.create(db_session, user_data)


@pytest.fixture
def auth_headers(registered_user: User) -> dict[str, str]:
    token = create_access_token(registered_user.id)

    return {"Authorization": f"Bearer {token}"}
