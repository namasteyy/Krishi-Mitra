from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

import app as app_module
from krishi import config

client = TestClient(app_module.app)


def test_health():
    assert client.get("/healthz").json()["ok"] is True


def test_outbound_requires_access_code():
    assert client.post("/api/call/outbound").status_code == 401
    assert client.post("/api/call/outbound", headers={"X-Access-Code": "wrong"}).status_code == 401


def test_outbound_rejects_unlisted_number():
    r = client.post("/api/call/outbound", headers={"X-Access-Code": "secret-code"}, json={"to": "+919999999999"})
    assert r.status_code == 403


def test_outbound_needs_twilio_config():
    r = client.post("/api/call/outbound", headers={"X-Access-Code": "secret-code"})
    assert r.status_code == 503


def test_token_requires_code_and_config():
    assert client.get("/api/voice/token").status_code == 401
    assert client.get("/api/voice/token", headers={"X-Access-Code": "secret-code"}).status_code == 503


def test_incoming_twiml_passes_caller(monkeypatch):
    monkeypatch.setattr(config, "TWILIO_AUTH_TOKEN", "")
    r = client.post("/voice/incoming", data={"From": "+919876543210", "Direction": "inbound"})
    assert r.status_code == 200
    assert "wss://testserver/voice/stream" in r.text
    assert 'name="caller" value="+919876543210"' in r.text


def test_incoming_hangs_up_on_voicemail(monkeypatch):
    monkeypatch.setattr(config, "TWILIO_AUTH_TOKEN", "")
    r = client.post("/voice/incoming", data={"AnsweredBy": "machine_start", "Direction": "outbound-api"})
    assert "<Hangup" in r.text


def test_twilio_signature_enforced(monkeypatch):
    monkeypatch.setattr(config, "TWILIO_AUTH_TOKEN", "tok")
    monkeypatch.setattr(config, "PUBLIC_HOST", "")
    data = {"From": "+911", "Direction": "inbound"}
    assert client.post("/voice/incoming", data=data).status_code == 403
    sig = RequestValidator("tok").compute_signature("https://testserver/voice/incoming", data)
    assert client.post("/voice/incoming", data=data, headers={"X-Twilio-Signature": sig}).status_code == 200


def test_media_stream_rejects_unsigned(monkeypatch):
    import pytest
    from starlette.websockets import WebSocketDisconnect
    monkeypatch.setattr(config, "TWILIO_AUTH_TOKEN", "tok")
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/voice/stream") as ws:
            ws.receive_text()
