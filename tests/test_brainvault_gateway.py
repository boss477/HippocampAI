from unittest.mock import Mock

from fastapi.testclient import TestClient

import brainvault_gateway as gateway


def test_owner_boundary(monkeypatch):
    monkeypatch.setenv("BRAINVAULT_OWNER", "alice")
    monkeypatch.setenv("BRAINVAULT_TOKEN", "z" * 40)
    client = TestClient(gateway.create_app())
    url = "/v1/memories:get"
    body = {"user_id": "alice"}
    upstream = Mock(status_code=200)
    post = Mock(return_value=upstream)
    monkeypatch.setattr(gateway.requests, "post", post)
    assert client.post(url, json=body).status_code == 401
    client.headers["Authorization"] = "Bearer " + "z" * 40
    assert client.post(url, json={"user_id": "bob"}).status_code == 403
    assert client.post(url, json=dict(body, filters={"session_id": "b"})).status_code == 403
    post.assert_not_called()
    upstream.json.return_value = [{"user_id": "bob"}]
    assert client.post(url, json=body).status_code == 502
    upstream.json.return_value = [body]
    assert client.post(url, json=body).json() == [body]
