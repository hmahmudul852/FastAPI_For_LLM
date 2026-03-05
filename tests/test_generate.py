import pytest
from fastapi.testclient import TestClient


def test_missing_api_key_is_unauthorized():
    from main import create_app

    app = create_app(api_key="secretkey", initial_credits=1, model="minimax-m2.5:cloud")
    client = TestClient(app)

    resp = client.post("/generate", json={"prompt": "hi"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Missing API Key"


def test_invalid_api_key_is_unauthorized():
    from main import create_app

    app = create_app(api_key="secretkey", initial_credits=1, model="minimax-m2.5:cloud")
    client = TestClient(app)

    resp = client.post("/generate", headers={"x-api-key": "wrong"}, json={"prompt": "hi"})
    assert resp.status_code == 401


def test_success_consumes_credit(monkeypatch):
    import main

    def fake_chat(*, model, messages):
        assert model == "minimax-m2.5:cloud"
        assert messages == [{"role": "user", "content": "hi"}]
        return {"message": {"content": "hello"}}

    monkeypatch.setattr(main.ollama, "chat", fake_chat)

    app = main.create_app(api_key="secretkey", initial_credits=1, model="minimax-m2.5:cloud")
    client = TestClient(app)

    ok = client.post("/generate", headers={"x-api-key": "secretkey"}, json={"prompt": "hi"})
    assert ok.status_code == 200
    assert ok.json() == {"response": "hello"}

    out = client.post("/generate", headers={"x-api-key": "secretkey"}, json={"prompt": "hi"})
    assert out.status_code == 401


def test_generation_failure_refunds_credit(monkeypatch):
    import main

    class Boom(Exception):
        pass

    def fake_chat(*, model, messages):
        raise Boom("down")

    monkeypatch.setattr(main.ollama, "chat", fake_chat)

    app = main.create_app(api_key="secretkey", initial_credits=1, model="minimax-m2.5:cloud")
    client = TestClient(app)

    bad = client.post("/generate", headers={"x-api-key": "secretkey"}, json={"prompt": "hi"})
    assert bad.status_code == 502

    # Credit should be refunded, so we can attempt again and still get 502 (not 401).
    bad2 = client.post("/generate", headers={"x-api-key": "secretkey"}, json={"prompt": "hi"})
    assert bad2.status_code == 502


def test_prompt_validation():
    from main import create_app

    app = create_app(api_key="secretkey", initial_credits=1, model="minimax-m2.5:cloud")
    client = TestClient(app)

    resp = client.post("/generate", headers={"x-api-key": "secretkey"}, json={"prompt": ""})
    assert resp.status_code == 422
