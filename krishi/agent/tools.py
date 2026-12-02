"""Functions Gemini can call. Docstrings and type hints become the tool schema, so keep them accurate."""

import datetime as dt
import logging
import threading
import time

import requests

from krishi import config
from krishi.agent import llm
from krishi.knowledge import crops, geo, schemes
from krishi.storage import profiles

log = logging.getLogger("krishi.tools")

AGMARKNET_URL = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"
CACHE_TTL = 30 * 60

_cache: dict = {}
_cache_lock = threading.Lock()


def _cached_get(url: str, params: dict, timeout: int = 10) -> dict:
    key = (url, tuple(sorted((k, v) for k, v in params.items() if k != "api-key")))
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < CACHE_TTL:
            return hit[1]
    r = requests.get(url, params=params, timeout=timeout)
    r.raise_for_status()
    data = r.json()
    with _cache_lock:
        if len(_cache) > 2000:
            _cache.clear()
        _cache[key] = (now, data)
    return data


def _parse_date(s: str) -> dt.date | None:
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except (TypeError, ValueError):
            continue
    return None


def _query_agmarknet(state: str, commodity: str, district: str = "") -> list:
    params = {
        "api-key": config.DATAGOV_API_KEY,
        "format": "json",
        "limit": 50,
        "filters[state.keyword]": state,
        "filters[commodity]": commodity,
    }
    if district:
        params["filters[district]"] = district
    return _cached_get(AGMARKNET_URL, params).get("records", []) or []


def get_mandi_prices(commodity: str, district: str = "", state: str = "") -> dict:
    """Get today's mandi (market) prices for a crop near the farmer.

    Args:
        commodity: Crop name as the farmer said it, in any language (e.g. "Wheat", "गेहूं", "kapas").
        district: The farmer's district (e.g. "Indore"). Strongly preferred.
        state: Indian state, if known (e.g. "Madhya Pradesh"). Optional when district is given.

    Returns prices in Rs per quintal with the mandi name and date, or ok=false when no
    price data is available. Never invent prices when ok is false.
    """
    log.info("get_mandi_prices commodity=%s district=%s state=%s", commodity, district, state)
    loc = (
        geo.resolve_district(district, state)
        if district
        else {"district": "", "state": geo.normalize_state(state) or "", "matched": False, "ambiguous": []}
    )
    if loc["ambiguous"] and not loc["state"]:
        return {
            "ok": False,
            "need": "state",
            "error": f"District '{loc['district']}' exists in several states: {', '.join(loc['ambiguous'])}. Ask which state.",
        }
    if not loc["state"]:
        return {
            "ok": False,
            "need": "state" if district else "district",
            "error": "Could not identify the farmer's state. Ask for their district and state.",
        }

    msp = crops.msp_for(commodity)
    if not config.DATAGOV_API_KEY:
        return {
            "ok": False,
            "error": "Live mandi prices are not configured on this server (no data.gov.in key).",
            "msp": msp,
        }

    names = crops.agmark_names(commodity)
    searches = []
    if loc["district"] and loc["matched"]:
        searches.append(("district", loc["district"]))
    searches.append(("state", ""))

    try:
        for level, dist in searches:
            for st in geo.state_spellings(loc["state"]):
                for name in names:
                    recs = _query_agmarknet(st, name, dist)
                    if recs:
                        return _format_prices(recs, level, loc, name, msp)
    except requests.RequestException as e:
        log.warning("Agmarknet request failed: %s", e)
        return {
            "ok": False,
            "error": "The government price service is not responding right now. Try again later.",
            "msp": msp,
        }
    except ValueError:
        return {"ok": False, "error": "The government price service sent an unreadable response.", "msp": msp}

    return {
        "ok": False,
        "error": f"No mandi has reported {commodity} prices in {loc['state']} today.",
        "msp": msp,
        "district": loc["district"],
        "state": loc["state"],
    }


def _format_prices(recs: list, level: str, loc: dict, commodity_name: str, msp: dict | None) -> dict:
    rows = []
    for r in recs:
        rows.append(
            {
                "market": r.get("market", ""),
                "district": r.get("district", ""),
                "variety": r.get("variety", ""),
                "min_price": r.get("min_price", ""),
                "max_price": r.get("max_price", ""),
                "modal_price": r.get("modal_price", ""),
                "date": r.get("arrival_date", ""),
            }
        )
    rows.sort(key=lambda x: _parse_date(x["date"]) or dt.date.min, reverse=True)
    rows = rows[:5]
    latest = _parse_date(rows[0]["date"]) if rows else None
    out = {
        "ok": True,
        "source": "Agmarknet via data.gov.in",
        "unit": "Rs per quintal",
        "commodity": commodity_name,
        "state": loc["state"],
        "level": level,
        "records": rows,
        "msp": msp,
    }
    if level == "state" and loc["district"]:
        out["note"] = (
            f"No price reported from {loc['district']} district today; "
            f"these are other mandis in {loc['state']}. Tell the farmer this."
        )
    if latest and (dt.date.today() - latest).days > 3:
        out["stale_note"] = f"Latest data is from {latest.isoformat()}. Tell the farmer the date."
    return out


def get_weather(location: str, state: str = "") -> dict:
    """3-day weather forecast with rain probability for the farmer's district or village.

    Args:
        location: District, town or village name (e.g. "Indore", "Nashik").
        state: Indian state, if known, to pick the right place when names repeat.
    """
    log.info("get_weather location=%s state=%s", location, state)
    loc = geo.resolve_district(location, state)
    name = loc["district"] if loc["matched"] else location
    try:
        geo_res = _cached_get(
            "https://geocoding-api.open-meteo.com/v1/search",
            {"name": name, "count": 10, "countryCode": "IN", "language": "en"},
        )
        results = geo_res.get("results") or []
        if loc["state"]:
            in_state = [p for p in results if (p.get("admin1") or "").lower() == loc["state"].lower()]
            results = in_state or results
        if not results:
            return {
                "ok": False,
                "error": f"Could not find '{location}' in India. Ask for the nearest town or district.",
            }
        place = results[0]
        fc = _cached_get(
            "https://api.open-meteo.com/v1/forecast",
            {
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "current": "temperature_2m,precipitation,relative_humidity_2m,wind_speed_10m",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum",
                "forecast_days": 3,
                "timezone": "Asia/Kolkata",
            },
        )
    except (requests.RequestException, ValueError, KeyError) as e:
        log.warning("weather lookup failed: %s", e)
        return {"ok": False, "error": "Weather service is not responding right now."}

    d = fc.get("daily", {})
    forecast = []

    def at(key: str, i: int):
        values = d.get(key, [])
        return values[i] if i < len(values) else None

    for i, day in enumerate(d.get("time", [])):
        forecast.append(
            {
                "date": day,
                "temp_max_c": at("temperature_2m_max", i),
                "temp_min_c": at("temperature_2m_min", i),
                "rain_probability_pct": at("precipitation_probability_max", i),
                "rain_mm": at("precipitation_sum", i),
            }
        )
    cur = fc.get("current", {})
    return {
        "ok": True,
        "place": place.get("name"),
        "district": place.get("admin2"),
        "state": place.get("admin1"),
        "current": {
            "temp_c": cur.get("temperature_2m"),
            "rain_mm": cur.get("precipitation"),
            "humidity_pct": cur.get("relative_humidity_2m"),
            "wind_kmh": cur.get("wind_speed_10m"),
        },
        "forecast": forecast,
    }


def get_scheme_info(scheme_query: str, state: str = "") -> dict:
    """Look up a government scheme for farmers (central, and state schemes where available).

    Args:
        scheme_query: Scheme name or what the farmer wants, in any language
            (e.g. "PM Kisan", "fasal bima", "solar pump", "pension", "loan").
        state: The farmer's state, so state-specific schemes can be included.
    """
    log.info("get_scheme_info query=%s state=%s", scheme_query, state)
    return schemes.lookup(scheme_query, state)


def _season(today: dt.date) -> str:
    m = today.month
    if 6 <= m <= 10:
        return "kharif"
    if m in (11, 12, 1, 2, 3):
        return "rabi"
    return "zaid (summer)"


def get_crop_advisory(
    crop: str, problem: str, district: str = "", state: str = "", crop_stage: str = ""
) -> dict:
    """Advice for a crop problem (pest, disease, yellowing, poor growth, fertiliser doubts).

    Args:
        crop: The affected crop, any language (e.g. "Cotton", "कपास").
        problem: Symptoms as the farmer described them (e.g. "leaves turning yellow", "सफेद मक्खी").
        district: Farmer's district, for local conditions.
        state: Farmer's state.
        crop_stage: Growth stage or days after sowing, if known (e.g. "flowering", "45 days").
    """
    log.info("get_crop_advisory crop=%s problem=%s district=%s state=%s", crop, problem, district, state)
    loc = (
        geo.resolve_district(district, state)
        if district
        else {"district": "", "state": geo.normalize_state(state) or ""}
    )
    where = ", ".join(x for x in (loc.get("district"), loc.get("state")) if x) or "India (region unknown)"
    today = dt.date.today()
    prompt = (
        "You are an agronomist advising a small farmer in India over the phone.\n"
        f"Crop: {crop}\nSymptoms: {problem}\nLocation: {where}\n"
        f"Season: {_season(today)} ({today.strftime('%B')})\nCrop stage: {crop_stage or 'unknown'}\n\n"
        "Reply in under 70 words, plain text, in this order:\n"
        "1. The most likely cause (say if it is uncertain and what to check in the field to confirm).\n"
        "2. One non-chemical or low-cost step first (cultural practice, neem-based, traps).\n"
        "3. Only if needed, one chemical commonly recommended by ICAR/state agriculture universities "
        "for this problem, by generic name, and tell them to follow the dose printed on the label.\n"
        "Rules: never suggest pesticides banned in India; never invent doses; "
        "if symptoms are unclear, say so and ask one clarifying question instead."
    )
    try:
        resp = llm.client().models.generate_content(model=config.GEMINI_MODEL, contents=prompt)
        advice = (resp.text or "").strip()
    except Exception as e:  # noqa: BLE001 - surface any provider failure to the model as data
        log.warning("crop advisory failed: %s", e)
        return {"ok": False, "error": "Advisory service is not available right now."}
    return {
        "ok": True,
        "advice": advice,
        "must_say": f"For spraying chemicals, confirm with your nearest Krishi Vigyan Kendra or Kisan Call Centre {schemes.KISAN_CALL_CENTRE}.",
    }


def make_profile_tools(phone: str) -> list:
    """Tools bound to one caller's phone number."""

    def save_farmer_profile(
        district: str = "", state: str = "", crops_grown: str = "", language: str = "", name: str = ""
    ) -> dict:
        """Remember details about this caller for future calls. Call this as soon as the farmer
        tells you their district, state, main crops, preferred language or name.

        Args:
            district: Farmer's district.
            state: Farmer's state.
            crops_grown: Comma-separated main crops (e.g. "wheat, soybean").
            language: Language the farmer speaks (e.g. "Hindi", "Marathi").
            name: Farmer's name, if they shared it.
        """
        if district:
            loc = geo.resolve_district(district, state)
            if loc["matched"]:
                district, state = loc["district"], loc["state"] or state
        if state:
            state = geo.normalize_state(state) or state
        saved = profiles.save(
            phone, district=district, state=state, crops=crops_grown, language=language, name=name
        )
        return {"ok": True, "saved": saved}

    return [save_farmer_profile]


BASE_TOOLS = [get_mandi_prices, get_weather, get_scheme_info, get_crop_advisory]
