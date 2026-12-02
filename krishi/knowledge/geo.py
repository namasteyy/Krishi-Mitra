"""District / state normalisation for India.

Farmers say their district the way they say it ("Indor", "इंदौर", "nasik"); government
APIs want an exact official spelling. This module maps the spoken form to the official
district and state names and knows a few alternate spellings Agmarknet uses.
"""

import difflib
import json
import os
import re
import unicodedata
from functools import lru_cache

_DATA = os.path.join(os.path.dirname(__file__), "data", "districts.json")

# Spoken / Devanagari / short forms -> official state name
STATE_ALIASES = {
    "up": "Uttar Pradesh",
    "उत्तर प्रदेश": "Uttar Pradesh",
    "uttarpradesh": "Uttar Pradesh",
    "mp": "Madhya Pradesh",
    "मध्य प्रदेश": "Madhya Pradesh",
    "madhyapradesh": "Madhya Pradesh",
    "ap": "Andhra Pradesh",
    "आंध्र प्रदेश": "Andhra Pradesh",
    "hp": "Himachal Pradesh",
    "हिमाचल प्रदेश": "Himachal Pradesh",
    "हिमाचल": "Himachal Pradesh",
    "राजस्थान": "Rajasthan",
    "महाराष्ट्र": "Maharashtra",
    "गुजरात": "Gujarat",
    "पंजाब": "Punjab",
    "हरियाणा": "Haryana",
    "बिहार": "Bihar",
    "झारखंड": "Jharkhand",
    "छत्तीसगढ़": "Chhattisgarh",
    "chattisgarh": "Chhattisgarh",
    "chhatisgarh": "Chhattisgarh",
    "ओडिशा": "Odisha",
    "उड़ीसा": "Odisha",
    "orissa": "Odisha",
    "पश्चिम बंगाल": "West Bengal",
    "बंगाल": "West Bengal",
    "wb": "West Bengal",
    "कर्नाटक": "Karnataka",
    "केरल": "Kerala",
    "तमिलनाडु": "Tamil Nadu",
    "तमिल नाडु": "Tamil Nadu",
    "tn": "Tamil Nadu",
    "तेलंगाना": "Telangana",
    "उत्तराखंड": "Uttarakhand",
    "uttaranchal": "Uttarakhand",
    "असम": "Assam",
    "गोवा": "Goa",
    "दिल्ली": "Delhi",
    "new delhi": "Delhi",
    "nct of delhi": "Delhi",
    "जम्मू कश्मीर": "Jammu and Kashmir",
    "j&k": "Jammu and Kashmir",
    "jammu kashmir": "Jammu and Kashmir",
    "त्रिपुरा": "Tripura",
    "मणिपुर": "Manipur",
    "मेघालय": "Meghalaya",
    "सिक्किम": "Sikkim",
    "pondicherry": "Puducherry",
    "पुडुचेरी": "Puducherry",
}

# Official name -> other spellings seen in Agmarknet / data.gov.in records.
AGMARKNET_STATE_VARIANTS = {
    "Chhattisgarh": ["Chattisgarh"],
    "Delhi": ["NCT of Delhi"],
    "Puducherry": ["Pondicherry"],
    "Odisha": ["Orissa"],
    "Uttarakhand": ["Uttrakhand"],
    "Andaman and Nicobar Islands": ["Andaman and Nicobar"],
}

# Common spoken / Devanagari district names -> official spelling (extend as needed).
DISTRICT_ALIASES = {
    "इंदौर": "Indore",
    "भोपाल": "Bhopal",
    "उज्जैन": "Ujjain",
    "देवास": "Dewas",
    "सीहोर": "Sehore",
    "जयपुर": "Jaipur",
    "कोटा": "Kota",
    "अलवर": "Alwar",
    "लखनऊ": "Lucknow",
    "कानपुर": "Kanpur Nagar",
    "आगरा": "Agra",
    "मेरठ": "Meerut",
    "बरेली": "Bareilly",
    "वाराणसी": "Varanasi",
    "बनारस": "Varanasi",
    "पटना": "Patna",
    "नासिक": "Nashik",
    "nasik": "Nashik",
    "पुणे": "Pune",
    "poona": "Pune",
    "नागपुर": "Nagpur",
    "अमरावती": "Amravati",
    "लुधियाना": "Ludhiana",
    "अमृतसर": "Amritsar",
    "करनाल": "Karnal",
    "हिसार": "Hisar",
    "अहमदाबाद": "Ahmedabad",
    "राजकोट": "Rajkot",
    "गुंटूर": "Guntur",
    "रायपुर": "Raipur",
    "रांची": "Ranchi",
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").strip().lower()
    s = re.sub(r"\b(district|zila|jila|zilla)\b|जिला|ज़िला", " ", s)
    return re.sub(r"[\s\-_.,]+", " ", s).strip()


@lru_cache(maxsize=1)
def _load() -> dict:
    with open(_DATA, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _district_index() -> dict:
    """normalised district -> list of (official district, state). Some names repeat across states."""
    idx: dict = {}
    for state, districts in _load().items():
        for d in districts:
            idx.setdefault(_norm(d), []).append((d, state))
    return idx


def states() -> list:
    return list(_load().keys())


def normalize_state(name: str) -> str | None:
    """Return the official state name for a spoken/abbreviated form, or None."""
    if not name or not name.strip():
        return None
    n = _norm(name)
    if n in STATE_ALIASES:
        return STATE_ALIASES[n]
    by_norm = {_norm(s): s for s in states()}
    if n in by_norm:
        return by_norm[n]
    for official, variants in AGMARKNET_STATE_VARIANTS.items():
        if n in (_norm(v) for v in variants):
            return official
    close = difflib.get_close_matches(n, list(by_norm), n=1, cutoff=0.8)
    return by_norm[close[0]] if close else None


def resolve_district(district: str, state: str = "") -> dict:
    """Map a spoken district (and optional state) to official names.

    Returns {"district", "state", "matched": bool, "ambiguous": [states...]}.
    """
    want_state = normalize_state(state) if state else None
    raw = (district or "").strip()
    if not raw:
        return {"district": "", "state": want_state or "", "matched": False, "ambiguous": []}

    n = _norm(DISTRICT_ALIASES.get(raw, DISTRICT_ALIASES.get(_norm(raw), raw)))
    idx = _district_index()
    hits = idx.get(n)
    if not hits:
        pool = list(idx)
        if want_state:
            pool = [k for k in pool if any(s == want_state for _, s in idx[k])]
        close = difflib.get_close_matches(n, pool, n=1, cutoff=0.75)
        hits = idx.get(close[0]) if close else None

    if not hits:
        return {"district": raw, "state": want_state or "", "matched": False, "ambiguous": []}

    if want_state:
        for d, s in hits:
            if s == want_state:
                return {"district": d, "state": s, "matched": True, "ambiguous": []}
    if len(hits) == 1:
        d, s = hits[0]
        return {"district": d, "state": s, "matched": True, "ambiguous": []}
    return {
        "district": hits[0][0],
        "state": want_state or "",
        "matched": True,
        "ambiguous": sorted({s for _, s in hits}),
    }


def state_spellings(state: str) -> list:
    """Official name followed by any alternate spellings used in Agmarknet data."""
    return [state, *AGMARKNET_STATE_VARIANTS.get(state, [])]
