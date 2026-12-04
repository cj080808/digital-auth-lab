import pytest
from starlette.websockets import WebSocketDisconnect


def register_and_login(client, username):
    client.post(
        "/api/auth/register",
        json={"username": username, "password": "Correct123"},
    )
    client.post(
        "/api/auth/login",
        json={"username": username, "password": "Correct123"},
    )


def test_private_history_is_scoped_to_authenticated_participants(client):
    register_and_login(client, "alice")
    alice = client.get("/api/auth/me").json()["data"]["id"]
    client.post("/api/auth/logout")
    register_and_login(client, "bob")
    bob = client.get("/api/auth/me").json()["data"]["id"]

    assert client.get(f"/api/messages/private/{alice}").status_code == 403
    assert client.post(f"/api/social/request/{alice}").status_code == 200
    assert client.post(f"/api/social/respond/{alice}", json={"accept": True}).status_code == 404
    client.post("/api/auth/login", json={"username": "alice", "password": "Correct123"})
    assert client.get("/api/social/requests").json()["data"][0]["incoming"]
    assert client.post(f"/api/social/respond/{bob}", json={"accept": True}).status_code == 200
    client.post("/api/auth/login", json={"username": "bob", "password": "Correct123"})
    assert client.get("/api/users").json()["data"][0]["id"] == alice
    with client.websocket_connect("/ws/chat") as socket:
        socket.send_json(
            {
                "type": "privateMessage",
                "requestId": "fd5afc1a-6969-44da-95cf-41c8b8a8d01d",
                "payload": {"receiverId": alice, "senderId": 999, "content": "hello"},
            }
        )
        accepted = socket.receive_json()
        assert accepted["type"] == "messageAccepted"

    history = client.get("/api/messages/private/1")
    assert history.status_code == 200
    assert history.json()["data"]["items"][0]["content"] == "hello"
    assert history.json()["data"]["items"][0]["senderId"] == bob


def test_contacts_after_login(client):
    assert client.get("/api/users").status_code == 401
    register_and_login(client, "alice")
    assert client.get("/api/users").json()["data"] == []
    register_and_login(client, "bob")
    contacts = client.get("/api/users").json()["data"]
    assert contacts == []
    peer = client.get("/api/social/search?username=alice").json()["data"]
    assert peer["state"] == "none"
    with client.websocket_connect("/ws/chat") as socket:
        socket.send_json({"type": "privateMessage", "payload": {"receiverId": peer["id"], "content": "hello"}})
        assert socket.receive_json()["payload"]["code"] == "FORBIDDEN"


def test_private_history_requires_authentication(client):
    response = client.get("/api/messages/private/1")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_websocket_requires_authentication(client):
    with pytest.raises(WebSocketDisconnect) as disconnect:
        with client.websocket_connect("/ws/chat"):
            pass
    assert disconnect.value.code == 4401


def test_discover_friend_through_plaza(client):
    url = "/api/social/posts"
    assert client.get(url).status_code == 401
    register_and_login(client, "alice")
    assert client.post(url, json={"content":"   "}).status_code == 400
    assert client.post(url, json={"content":"找一起学习 PKI 的同学"}).status_code == 201
    own = client.get(url).json()["data"]["items"][0]
    assert own["state"] == "self"
    register_and_login(client, "bob")
    post = client.get(url).json()["data"]["items"][0]
    assert post["author"]["username"] == "alice" and post["state"] == "none"
    client.post(f"/api/social/request/{post['author']['id']}").raise_for_status()
    assert client.get(url).json()["data"]["items"][0]["state"] == "sent"
    assert client.get("/api/users").json()["data"] == []
