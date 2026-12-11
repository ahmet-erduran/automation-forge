import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from forge import api, auth, worker
from forge.config import settings
from forge.db import Base, User, database


@pytest.fixture
def store(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{(tmp_path / 'forge.sqlite3').as_posix()}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)

    def test_database():
        with sessions() as db:
            yield db

    monkeypatch.setenv("FORGE_SECURE_COOKIES", "false")
    for option, value in (
        ("FORGE_PROVIDER", "mock"),
        ("FORGE_LLM_MODEL", ""),
        ("FORGE_LLM_URL", ""),
        ("FORGE_FORM_WEBHOOK_URL", ""),
        ("FORGE_FETCH_URLS", "[]"),
    ):
        monkeypatch.setenv(option, value)
    settings.cache_clear()
    monkeypatch.setattr(worker, "Sessions", sessions)
    api.app.dependency_overrides[database] = test_database
    api.app.dependency_overrides[auth.throttle] = lambda: None
    common_password = auth.password_hash("example-long-passphrase")
    with sessions.begin() as db:
        db.add_all(
            [User(username=role, role=role, password_hash=common_password) for role in auth.ROLES]
        )
    try:
        yield sessions
    finally:
        api.app.dependency_overrides.clear()
        engine.dispose()
        settings.cache_clear()


@pytest.fixture
def client(store):
    with TestClient(api.app) as client:
        yield client


@pytest.fixture
def bearer(client):
    def log_in(role):
        response = client.post(
            "/api/auth/token",
            json={
                "username": role,
                "password": "example-long-passphrase",
            },
        )
        assert response.status_code == 200
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    return log_in


def test_migration_round_trip(tmp_path, monkeypatch):
    from forge import db

    engine = create_engine(f"sqlite+pysqlite:///{(tmp_path / 'migration.sqlite3').as_posix()}")
    monkeypatch.setattr(db, "engine", engine)
    conf = Config("alembic.ini")
    command.upgrade(conf, "head")
    command.check(conf)
    command.downgrade(conf, "base")
    assert "executions" not in __import__("sqlalchemy").inspect(engine).get_table_names()
    engine.dispose()
