from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_security_headers_and_request_id():
    r = client.get("/api/health", headers={"X-Request-ID": "abc123"})
    assert r.headers["X-Request-ID"] == "abc123"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert client.get("/api/health").headers["X-Request-ID"]


def test_login_is_rate_limited(monkeypatch):
    monkeypatch.setenv("KEMA_LOGIN_RATE_PER_MIN", "3")
    codes = [client.post("/api/auth/login", json={"username": "nobody", "password": "x"}).status_code for _ in range(5)]
    assert codes[:3] == [401, 401, 401]
    assert codes[3:] == [429, 429]
    r = client.post("/api/auth/login", json={"username": "nobody", "password": "x"})
    assert int(r.headers["Retry-After"]) >= 1


def test_limit_zero_disables(monkeypatch):
    monkeypatch.setenv("KEMA_LOGIN_RATE_PER_MIN", "0")
    codes = {client.post("/api/auth/login", json={"username": "nobody", "password": "x"}).status_code for _ in range(15)}
    assert codes == {401}
