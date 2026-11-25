from fastapi.testclient import TestClient


API = "/api/v1"


def test_health(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_register_login_me_flow(client: TestClient, unique_email: str):
    password = "Career123"
    nickname = "测试用户"

    reg = client.post(
        f"{API}/auth/register",
        json={"email": unique_email, "password": password, "nickname": nickname},
    )
    assert reg.status_code == 200, reg.text
    body = reg.json()
    assert body["code"] == 0
    assert body["data"]["access_token"]
    assert body["data"]["user"]["email"] == unique_email.lower()
    token = body["data"]["access_token"]

    me = client.get(
        f"{API}/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me.status_code == 200
    assert me.json()["data"]["nickname"] == nickname

    login = client.post(
        f"{API}/auth/login",
        json={"email": unique_email, "password": password},
    )
    assert login.status_code == 200
    assert login.json()["data"]["access_token"]


def test_register_duplicate_email(client: TestClient, unique_email: str):
    payload = {
        "email": unique_email,
        "password": "Career123",
        "nickname": "用户A",
    }
    assert client.post(f"{API}/auth/register", json=payload).status_code == 200
    dup = client.post(f"{API}/auth/register", json=payload)
    assert dup.status_code == 400
    assert "已被注册" in dup.json()["detail"]


def test_login_wrong_password(client: TestClient, unique_email: str):
    client.post(
        f"{API}/auth/register",
        json={"email": unique_email, "password": "Career123", "nickname": "用户B"},
    )
    bad = client.post(
        f"{API}/auth/login",
        json={"email": unique_email, "password": "Wrong999"},
    )
    assert bad.status_code == 401


def test_protected_without_token(client: TestClient):
    resp = client.get(f"{API}/auth/me")
    assert resp.status_code == 401


def test_protected_with_invalid_token(client: TestClient):
    resp = client.get(
        f"{API}/auth/me",
        headers={"Authorization": "Bearer invalid.token.value"},
    )
    assert resp.status_code == 401


def test_user_data_isolation(client: TestClient):
    email_a = f"iso_a_{__import__('uuid').uuid4().hex[:8]}@example.com"
    email_b = f"iso_b_{__import__('uuid').uuid4().hex[:8]}@example.com"

    ra = client.post(
        f"{API}/auth/register",
        json={"email": email_a, "password": "Career123", "nickname": "隔离甲"},
    )
    rb = client.post(
        f"{API}/auth/register",
        json={"email": email_b, "password": "Career123", "nickname": "隔离乙"},
    )
    token_a = ra.json()["data"]["access_token"]
    token_b = rb.json()["data"]["access_token"]

    me_a = client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {token_a}"})
    me_b = client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {token_b}"})
    assert me_a.json()["data"]["email"] == email_a.lower()
    assert me_b.json()["data"]["email"] == email_b.lower()
    assert me_a.json()["data"]["id"] != me_b.json()["data"]["id"]

    upd = client.put(
        f"{API}/users/me",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"target_position": "AI 工程师", "city": "上海"},
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["profile"]["target_position"] == "AI 工程师"

    me_b2 = client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {token_b}"})
    assert me_b2.json()["data"]["profile"]["target_position"] is None


def test_change_password(client: TestClient, unique_email: str):
    client.post(
        f"{API}/auth/register",
        json={"email": unique_email, "password": "Career123", "nickname": "改密用户"},
    )
    login = client.post(
        f"{API}/auth/login",
        json={"email": unique_email, "password": "Career123"},
    )
    token = login.json()["data"]["access_token"]

    changed = client.post(
        f"{API}/users/me/password",
        headers={"Authorization": f"Bearer {token}"},
        json={"old_password": "Career123", "new_password": "Career456"},
    )
    assert changed.status_code == 200

    old_login = client.post(
        f"{API}/auth/login",
        json={"email": unique_email, "password": "Career123"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        f"{API}/auth/login",
        json={"email": unique_email, "password": "Career456"},
    )
    assert new_login.status_code == 200
