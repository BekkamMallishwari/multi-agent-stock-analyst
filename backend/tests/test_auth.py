from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main
from database import Base
from services.auth import create_access_token, decode_access_token
from tests.test_persistence import snapshot
from agents import supervisor


def client_for(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'auth.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with factory() as session:
            yield session

    main.app.dependency_overrides[main.get_db] = override_db
    return TestClient(main.app), engine


def test_registration_and_duplicate_email(tmp_path):
    client, engine = client_for(tmp_path)
    try:
        created = client.post("/api/auth/register", json={"name": "Ada", "email": "ADA@example.com", "password": "correct horse battery"})
        assert created.status_code == 201
        assert created.json() == {"id": 1, "name": "Ada", "email": "ada@example.com"}
        duplicate = client.post("/api/auth/register", json={"name": "Other", "email": "ada@example.com", "password": "correct horse battery"})
        assert duplicate.status_code == 409
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


def test_login_and_invalid_credentials(tmp_path):
    client, engine = client_for(tmp_path)
    try:
        client.post("/api/auth/register", json={"name": "Ada", "email": "ada@example.com", "password": "correct horse battery"})
        logged_in = client.post("/api/auth/login", json={"email": "ada@example.com", "password": "correct horse battery"})
        assert logged_in.status_code == 200
        assert logged_in.json()["token_type"] == "bearer"
        assert logged_in.json()["user"]["email"] == "ada@example.com"
        invalid = client.post("/api/auth/login", json={"email": "ada@example.com", "password": "wrong password"})
        assert invalid.status_code == 401
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


def test_jwt_validation_and_expiration(monkeypatch):
    monkeypatch.setattr("services.auth.JWT_SECRET_KEY", "test-secret")
    token = create_access_token(7)
    assert decode_access_token(token) == 7
    from jose import jwt
    expired = jwt.encode({"sub": "7", "exp": datetime.now(timezone.utc) - timedelta(seconds=1)}, "test-secret", algorithm="HS256")
    try:
        decode_access_token(expired)
    except ValueError:
        pass
    else:
        raise AssertionError("Expired token should be rejected")


def test_protected_saved_stock_operations_and_ownership(tmp_path):
    client, engine = client_for(tmp_path)
    try:
        client.post("/api/auth/register", json={"name": "One", "email": "one@example.com", "password": "password one"})
        token_one = client.post("/api/auth/login", json={"email": "one@example.com", "password": "password one"}).json()["access_token"]
        client.post("/api/auth/register", json={"name": "Two", "email": "two@example.com", "password": "password two"})
        token_two = client.post("/api/auth/login", json={"email": "two@example.com", "password": "password two"}).json()["access_token"]
        no_auth = client.get("/api/stocks/saved")
        assert no_auth.status_code == 401
        headers_one = {"Authorization": f"Bearer {token_one}"}
        saved = client.post("/api/stocks/saved", json={"ticker": "AAPL", "company_name": "Apple"}, headers=headers_one)
        assert saved.status_code == 201
        duplicate = client.post("/api/stocks/saved", json={"ticker": "AAPL"}, headers=headers_one)
        assert duplicate.status_code == 409
        assert client.get("/api/stocks/saved", headers=headers_one).json()[0]["ticker"] == "AAPL"
        assert client.get("/api/stocks/saved", headers={"Authorization": f"Bearer {token_two}"}).json() == []
        assert client.delete(f"/api/stocks/saved/{saved.json()['id']}", headers={"Authorization": f"Bearer {token_two}"}).status_code == 404
        assert client.delete(f"/api/stocks/saved/{saved.json()['id']}", headers=headers_one).status_code == 204
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


def test_research_history_requires_auth_and_isolated_by_user(monkeypatch, tmp_path):
    client, engine = client_for(tmp_path)
    monkeypatch.setattr(main, "fetch_stock_data", lambda ticker: snapshot())
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: "Summary")
    try:
        client.post("/api/auth/register", json={"name": "One", "email": "one@example.com", "password": "password one"})
        token_one = client.post("/api/auth/login", json={"email": "one@example.com", "password": "password one"}).json()["access_token"]
        client.post("/api/auth/register", json={"name": "Two", "email": "two@example.com", "password": "password two"})
        token_two = client.post("/api/auth/login", json={"email": "two@example.com", "password": "password two"}).json()["access_token"]
        report = client.post("/api/research", json={"ticker": "TEST"}, headers={"Authorization": f"Bearer {token_one}"})
        assert report.status_code == 200
        history = client.get("/api/research/history", headers={"Authorization": f"Bearer {token_one}"})
        assert len(history.json()["items"]) == 1
        report_id = history.json()["items"][0]["id"]
        assert client.get("/api/research/history", headers={"Authorization": f"Bearer {token_two}"}).json()["items"] == []
        assert client.get(f"/api/research/history/{report_id}", headers={"Authorization": f"Bearer {token_two}"}).status_code == 404
        assert client.get(f"/api/research/history/{report_id}/export/markdown", headers={"Authorization": f"Bearer {token_two}"}).status_code == 404
        assert client.get(f"/api/research/history/{report_id}/export/pdf", headers={"Authorization": f"Bearer {token_two}"}).status_code == 404
        assert client.get("/api/research/history").status_code == 401
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()
