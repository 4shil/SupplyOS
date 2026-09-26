import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.seed import seed_demo_database
from app.services.workflow_engine import ensure_prebuilt_workflows


@pytest.fixture()
def test_db(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_supplyos.db"
    models_dir = tmp_path / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    copilot_cfg = tmp_path / "copilot_config.json"

    monkeypatch.setattr(settings, "models_dir", models_dir)
    monkeypatch.setattr(settings, "copilot_config_path", copilot_cfg)

    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    db = TestingSession()
    seed_demo_database(db, force_reset=False)
    ensure_prebuilt_workflows(db)
    try:
        yield db, TestingSession
    finally:
        db.close()
        engine.dispose()


@pytest.fixture()
def client(test_db):
    db, TestingSession = test_db

    def override_get_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
