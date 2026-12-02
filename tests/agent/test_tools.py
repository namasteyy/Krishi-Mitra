import pytest

from krishi import config
from krishi.agent import tools


@pytest.fixture(autouse=True)
def clear_cache():
    tools._cache.clear()
    yield


def test_mandi_without_key_never_invents_prices(monkeypatch):
    monkeypatch.setattr(config, "DATAGOV_API_KEY", "")
    r = tools.get_mandi_prices("wheat", "Indore")
    assert r["ok"] is False and "records" not in r
    assert r["msp"]["crop"] == "wheat"


def test_mandi_falls_back_from_district_to_state(monkeypatch):
    monkeypatch.setattr(config, "DATAGOV_API_KEY", "k")
    calls = []

    def fake(state, commodity, district=""):
        calls.append((state, commodity, district))
        if district:
            return []
        return [
            {
                "market": "Dewas",
                "district": "Dewas",
                "min_price": "2400",
                "max_price": "2600",
                "modal_price": "2500",
                "arrival_date": "01/12/2026",
            }
        ]

    monkeypatch.setattr(tools, "_query_agmarknet", fake)
    r = tools.get_mandi_prices("गेहूं", "Indore")
    assert r["ok"] and r["level"] == "state" and "Indore" in r["note"]
    assert r["records"][0]["market"] == "Dewas"
    assert calls[0] == ("Madhya Pradesh", "Wheat", "Indore")


def test_mandi_no_data_is_honest(monkeypatch):
    monkeypatch.setattr(config, "DATAGOV_API_KEY", "k")
    monkeypatch.setattr(tools, "_query_agmarknet", lambda *a, **k: [])
    r = tools.get_mandi_prices("wheat", "Indore")
    assert r["ok"] is False and "records" not in r


def test_mandi_tries_agmarknet_state_spelling(monkeypatch):
    monkeypatch.setattr(config, "DATAGOV_API_KEY", "k")
    seen = []

    def fake(state, commodity, district=""):
        seen.append(state)
        return [{"market": "Raipur", "arrival_date": "01/12/2026"}] if state == "Chattisgarh" else []

    monkeypatch.setattr(tools, "_query_agmarknet", fake)
    assert tools.get_mandi_prices("paddy", "Raipur")["ok"]
    assert "Chhattisgarh" in seen and "Chattisgarh" in seen


def test_mandi_ambiguous_district_asks_state():
    r = tools.get_mandi_prices("wheat", "Aurangabad")
    assert r["ok"] is False and r["need"] == "state"


def test_mandi_service_down(monkeypatch):
    import requests

    monkeypatch.setattr(config, "DATAGOV_API_KEY", "k")

    def boom(*a, **k):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(tools, "_query_agmarknet", boom)
    r = tools.get_mandi_prices("wheat", "Indore")
    assert r["ok"] is False and "not responding" in r["error"]


def test_weather_prefers_place_in_state(monkeypatch):
    responses = {
        "https://geocoding-api.open-meteo.com/v1/search": {
            "results": [
                {
                    "name": "Aurangabad",
                    "admin1": "Bihar",
                    "admin2": "Aurangabad",
                    "latitude": 24.7,
                    "longitude": 84.4,
                },
                {
                    "name": "Aurangabad",
                    "admin1": "Maharashtra",
                    "admin2": "Aurangabad",
                    "latitude": 19.9,
                    "longitude": 75.3,
                },
            ]
        },
        "https://api.open-meteo.com/v1/forecast": {
            "current": {"temperature_2m": 25},
            "daily": {"time": ["2026-12-02"], "precipitation_probability_max": [10]},
        },
    }
    seen = {}

    def fake(url, params, timeout=10):
        seen[url] = params
        return responses[url]

    monkeypatch.setattr(tools, "_cached_get", fake)
    r = tools.get_weather("Aurangabad", "Maharashtra")
    assert r["ok"] and r["state"] == "Maharashtra"
    assert seen["https://api.open-meteo.com/v1/forecast"]["latitude"] == 19.9
    assert r["forecast"][0]["rain_probability_pct"] == 10


def test_profile_tool(tmp_path):
    from krishi.storage import profiles

    profiles.reset_for_tests(str(tmp_path / "t.db"))
    save = tools.make_profile_tools("+911234")[0]
    out = save(district="nasik", crops_grown="onion, grapes", language="Marathi")
    assert out["saved"] == {
        "district": "Nashik",
        "state": "Maharashtra",
        "crops": "onion, grapes",
        "language": "Marathi",
    }
    profiles.record_call("+911234")
    assert profiles.get("+911234")["calls"] == 1
    save(name="Ramesh")
    assert profiles.get("+911234")["district"] == "Nashik"
