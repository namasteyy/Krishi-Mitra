"""Crop names and Minimum Support Prices.

`CROPS` maps a canonical crop key to:
  - agmark: commodity names to try, in order, against the Agmarknet dataset on data.gov.in
            (the dataset filter is an exact match and spellings vary between releases)
  - aliases: how farmers say it — English, Hindi (Devanagari + Roman) and some regional names
"""

import difflib
import re
import unicodedata

CROPS = {
    "wheat": {"agmark": ["Wheat"], "aliases": ["गेहूं", "गेहूँ", "gehun", "gehu", "gehoon", "kanak", "ਕਣਕ", "गहू"]},
    "paddy": {
        "agmark": ["Paddy(Dhan)(Common)", "Paddy(Common)", "Paddy(Dhan)(Basmati)"],
        "aliases": ["धान", "dhan", "paddy", "भात", "నెల్లు", "vadlu", "ধান"],
    },
    "rice": {"agmark": ["Rice"], "aliases": ["चावल", "chawal", "chaval", "అన్నం", "chaul"]},
    "basmati": {"agmark": ["Paddy(Dhan)(Basmati)", "Rice"], "aliases": ["बासमती", "basmati"]},
    "maize": {"agmark": ["Maize"], "aliases": ["मक्का", "makka", "makki", "corn", "मका", "మొక్కజొన్న"]},
    "jowar": {
        "agmark": ["Jowar(Sorghum)"],
        "aliases": ["ज्वार", "jowar", "jwar", "sorghum", "जोंधळा", "జొన్నలు"],
    },
    "bajra": {
        "agmark": ["Bajra(Pearl Millet/Cumbu)"],
        "aliases": ["बाजरा", "bajra", "bajri", "pearl millet", "बाजरी"],
    },
    "ragi": {
        "agmark": ["Ragi (Finger Millet)"],
        "aliases": ["रागी", "ragi", "nachni", "मंडुआ", "mandua", "finger millet"],
    },
    "barley": {"agmark": ["Barley (Jau)"], "aliases": ["जौ", "jau", "barley"]},
    "gram": {
        "agmark": ["Bengal Gram(Gram)(Whole)", "Bengal Gram(Gram)"],
        "aliases": ["चना", "chana", "channa", "chickpea", "हरभरा", "harbhara", "bengal gram"],
    },
    "tur": {
        "agmark": ["Arhar (Tur/Red Gram)(Whole)", "Arhar(Tur/Red Gram)(Whole)"],
        "aliases": ["अरहर", "तुअर", "तूर", "arhar", "tur", "toor", "red gram", "pigeon pea"],
    },
    "moong": {
        "agmark": ["Green Gram (Moong)(Whole)", "Green Gram(Moong)(Whole)"],
        "aliases": ["मूंग", "moong", "mung", "green gram"],
    },
    "urad": {
        "agmark": ["Black Gram (Urd Beans)(Whole)", "Black Gram(Urd Beans)(Whole)"],
        "aliases": ["उड़द", "उडद", "urad", "urd", "black gram"],
    },
    "masoor": {
        "agmark": ["Lentil (Masur)(Whole)", "Masur Dal"],
        "aliases": ["मसूर", "masoor", "masur", "lentil"],
    },
    "soybean": {"agmark": ["Soyabean"], "aliases": ["सोयाबीन", "soyabean", "soybean", "soya"]},
    "mustard": {
        "agmark": ["Mustard"],
        "aliases": ["सरसों", "sarson", "sarso", "rai", "राई", "mustard", "rapeseed"],
    },
    "groundnut": {
        "agmark": ["Groundnut"],
        "aliases": ["मूंगफली", "moongphali", "mungfali", "शेंगदाणा", "peanut", "groundnut", "వేరుశెనగ"],
    },
    "sesame": {"agmark": ["Sesamum(Sesame,Gingelly,Til)"], "aliases": ["तिल", "til", "sesame", "gingelly"]},
    "sunflower": {"agmark": ["Sunflower"], "aliases": ["सूरजमुखी", "surajmukhi", "sunflower"]},
    "castor": {"agmark": ["Castor Seed"], "aliases": ["अरंडी", "arandi", "castor"]},
    "cotton": {
        "agmark": ["Cotton"],
        "aliases": ["कपास", "kapas", "cotton", "नरमा", "narma", "कापूस", "kapus", "పత్తి"],
    },
    "sugarcane": {"agmark": ["Sugarcane"], "aliases": ["गन्ना", "ganna", "sugarcane", "ऊस"]},
    "onion": {
        "agmark": ["Onion"],
        "aliases": ["प्याज", "प्याज़", "pyaj", "pyaaz", "kanda", "कांदा", "onion", "ఉల్లి"],
    },
    "potato": {"agmark": ["Potato"], "aliases": ["आलू", "aloo", "alu", "बटाटा", "batata", "potato"]},
    "tomato": {"agmark": ["Tomato"], "aliases": ["टमाटर", "tamatar", "tomato", "टोमॅटो"]},
    "garlic": {"agmark": ["Garlic"], "aliases": ["लहसुन", "lahsun", "garlic", "लसूण"]},
    "ginger": {"agmark": ["Ginger(Green)", "Ginger(Dry)"], "aliases": ["अदरक", "adrak", "ginger"]},
    "green_chilli": {
        "agmark": ["Green Chilli"],
        "aliases": ["हरी मिर्च", "hari mirch", "green chilli", "mirchi"],
    },
    "dry_chilli": {
        "agmark": ["Dry Chillies"],
        "aliases": ["लाल मिर्च", "lal mirch", "red chilli", "dry chilli"],
    },
    "turmeric": {"agmark": ["Turmeric"], "aliases": ["हल्दी", "haldi", "turmeric"]},
    "cumin": {"agmark": ["Cumin Seed(Jeera)"], "aliases": ["जीरा", "jeera", "jira", "cumin"]},
    "coriander": {
        "agmark": ["Coriander(Leaves)", "Corriander seed"],
        "aliases": ["धनिया", "dhaniya", "coriander"],
    },
    "brinjal": {"agmark": ["Brinjal"], "aliases": ["बैंगन", "baingan", "brinjal", "वांगी"]},
    "cauliflower": {"agmark": ["Cauliflower"], "aliases": ["फूलगोभी", "phool gobhi", "gobhi", "cauliflower"]},
    "cabbage": {"agmark": ["Cabbage"], "aliases": ["पत्तागोभी", "patta gobhi", "band gobhi", "cabbage"]},
    "okra": {"agmark": ["Bhindi(Ladies Finger)"], "aliases": ["भिंडी", "bhindi", "okra", "ladies finger"]},
    "banana": {"agmark": ["Banana", "Banana - Green"], "aliases": ["केला", "kela", "banana", "केळी"]},
    "mango": {"agmark": ["Mango"], "aliases": ["आम", "aam", "mango", "आंबा"]},
    "apple": {"agmark": ["Apple"], "aliases": ["सेब", "seb", "apple"]},
}

# Minimum Support Price, Rs per quintal. MSP changes every season: update these when the
# Cabinet (CCEA) announces new rates. Source: Press Information Bureau releases.
MSP_SEASON = {"kharif": "Kharif 2025-26", "rabi": "Rabi marketing season 2026-27"}
MSP = {
    # Kharif 2025-26
    "paddy": ("kharif", 2369, "Common paddy; Grade A is Rs 2389"),
    "jowar": ("kharif", 3699, "Hybrid; Maldandi is Rs 3749"),
    "bajra": ("kharif", 2775, ""),
    "ragi": ("kharif", 4886, ""),
    "maize": ("kharif", 2400, ""),
    "tur": ("kharif", 8000, ""),
    "moong": ("kharif", 8768, ""),
    "urad": ("kharif", 7800, ""),
    "groundnut": ("kharif", 7263, ""),
    "sunflower": ("kharif", 7721, ""),
    "soybean": ("kharif", 5328, "Yellow soybean"),
    "sesame": ("kharif", 9846, ""),
    "cotton": ("kharif", 7710, "Medium staple; long staple is Rs 8110"),
    # Rabi marketing season 2026-27
    "wheat": ("rabi", 2585, ""),
    "barley": ("rabi", 2150, ""),
    "gram": ("rabi", 5875, ""),
    "masoor": ("rabi", 7000, ""),
    "mustard": ("rabi", 6200, "Rapeseed and mustard"),
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").strip().lower()
    return re.sub(r"[\s\-_.,()]+", " ", s).strip()


def _alias_index() -> dict:
    idx = {}
    for key, info in CROPS.items():
        idx[_norm(key)] = key
        for a in info["aliases"]:
            idx[_norm(a)] = key
        for name in info["agmark"]:
            idx[_norm(name)] = key
    return idx


_INDEX = _alias_index()


def resolve_crop(name: str) -> str | None:
    """Canonical crop key for a spoken crop name, or None if unknown."""
    n = _norm(name)
    if not n:
        return None
    if n in _INDEX:
        return _INDEX[n]
    # "gehun ka bhav" / "kapas ki fasal" -> look for an alias inside the phrase
    for alias in sorted(_INDEX, key=len, reverse=True):
        if len(alias) >= 3 and re.search(rf"(^|\s){re.escape(alias)}(\s|$)", n):
            return _INDEX[alias]
    close = difflib.get_close_matches(n, list(_INDEX), n=1, cutoff=0.8)
    return _INDEX[close[0]] if close else None


def agmark_names(name: str) -> list:
    """Commodity names to try against Agmarknet. Falls back to the raw input."""
    key = resolve_crop(name)
    if key:
        return CROPS[key]["agmark"]
    return [name.strip().title()] if name and name.strip() else []


def msp_for(name: str) -> dict | None:
    key = resolve_crop(name)
    if not key or key not in MSP:
        return None
    season, price, note = MSP[key]
    return {"crop": key, "msp_per_quintal": price, "season": MSP_SEASON[season], "note": note}
