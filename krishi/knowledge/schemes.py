"""Government farm schemes.

Central schemes apply everywhere. STATE_SCHEMES is keyed by official state name (see geo.py)
and is intentionally empty until each entry has been checked against the state's
agriculture department website — wrong scheme details do real harm to farmers.
"""

import re
import unicodedata

from krishi.knowledge import geo

KISAN_CALL_CENTRE = "1800-180-1551"

CENTRAL_SCHEMES = {
    "PM-KISAN": {
        "name": "Pradhan Mantri Kisan Samman Nidhi (PM-KISAN)",
        "aliases": [
            "pm kisan",
            "pmkisan",
            "kisan samman",
            "samman nidhi",
            "किसान सम्मान",
            "सम्मान निधि",
            "6000",
        ],
        "benefit": "Rs 6,000 per year in three installments of Rs 2,000, paid directly into the bank account of land-holding farmer families.",
        "eligibility": "Farmer families that own cultivable land. Income-tax payers, government employees and professionals are excluded. e-KYC is mandatory.",
        "apply": "Register on pmkisan.gov.in, through the PM-Kisan app, or at a Common Service Centre (CSC).",
        "docs": "Aadhaar, land ownership record, bank account linked with Aadhaar, mobile number.",
        "helpline": "155261",
    },
    "PMFBY": {
        "name": "Pradhan Mantri Fasal Bima Yojana (PMFBY)",
        "aliases": ["fasal bima", "crop insurance", "pmfby", "फसल बीमा", "बीमा", "bima", "insurance"],
        "benefit": "Low-premium crop insurance against natural calamities, pests and diseases. Farmer premium is 2% for kharif, 1.5% for rabi and 5% for commercial or horticulture crops.",
        "eligibility": "All farmers growing notified crops in notified areas, including tenant farmers and sharecroppers.",
        "apply": "Through your bank, a CSC, the PMFBY portal pmfby.gov.in, or the Crop Insurance app, before the cut-off date for the season.",
        "docs": "Land record, sowing certificate, Aadhaar, bank passbook, tenancy agreement if a tenant.",
    },
    "KCC": {
        "name": "Kisan Credit Card (KCC)",
        "aliases": [
            "kisan credit",
            "credit card",
            "kcc",
            "क्रेडिट",
            "किसान क्रेडिट",
            "loan",
            "लोन",
            "karz",
            "कर्ज",
        ],
        "benefit": "Short-term crop loans at low interest. With prompt repayment the effective interest is about 4% per year on loans up to Rs 3 lakh.",
        "eligibility": "Owner cultivators, tenant farmers, sharecroppers, self-help groups, and also animal husbandry and fisheries farmers.",
        "apply": "At any commercial bank, cooperative bank or regional rural bank.",
        "docs": "Land records, Aadhaar or other ID, address proof, passport-size photo.",
    },
    "Soil Health Card": {
        "name": "Soil Health Card Scheme",
        "aliases": ["soil", "mitti", "मिट्टी", "health card", "soil test", "मिट्टी जांच"],
        "benefit": "Free soil testing with a card that tells which nutrients and how much fertiliser your field needs.",
        "eligibility": "All farmers.",
        "apply": "Contact your block agriculture officer or nearest soil testing lab or KVK.",
        "docs": "Land details and Aadhaar.",
    },
    "PMKSY": {
        "name": "Pradhan Mantri Krishi Sinchayee Yojana (PMKSY) - Per Drop More Crop",
        "aliases": ["sinchai", "sinchayee", "सिंचाई", "irrigation", "drip", "sprinkler", "ड्रिप", "pmksy"],
        "benefit": "Subsidy on drip and sprinkler irrigation, typically 55% for small and marginal farmers and 45% for others. States may add a top-up.",
        "eligibility": "Farmers with cultivable land and a water source.",
        "apply": "Apply to the district agriculture or horticulture department, often through the state's online portal.",
        "docs": "Land record, Aadhaar, bank passbook, quotation or layout from an approved supplier.",
    },
    "PM-KUSUM": {
        "name": "PM-KUSUM (solar pumps)",
        "aliases": ["kusum", "solar", "सोलर", "pump", "पंप", "solar pump"],
        "benefit": "Subsidy for standalone solar pumps and for solarising existing grid-connected pumps. Central and state subsidy together usually cover about 60%, and a bank loan can cover a further 30%.",
        "eligibility": "Individual farmers, groups of farmers, FPOs and cooperatives.",
        "apply": "Through your state's renewable energy or agriculture department portal. Beware of fake websites asking for registration fees.",
        "docs": "Aadhaar, land record, bank details.",
    },
    "PM-KMY": {
        "name": "Pradhan Mantri Kisan Maan-Dhan Yojana (farmer pension)",
        "aliases": ["pension", "पेंशन", "maandhan", "maan dhan", "मानधन", "budhapa"],
        "benefit": "Pension of Rs 3,000 per month after age 60.",
        "eligibility": "Small and marginal farmers aged 18 to 40. Monthly contribution is Rs 55 to Rs 200 depending on age, and the government matches it.",
        "apply": "At a Common Service Centre (CSC).",
        "docs": "Aadhaar and savings bank account.",
    },
    "e-NAM": {
        "name": "e-NAM (National Agriculture Market)",
        "aliases": ["enam", "e nam", "ई नाम", "online mandi", "ऑनलाइन मंडी"],
        "benefit": "Sell produce online to buyers from other mandis, with payment directly to your bank account.",
        "eligibility": "Farmers selling in an e-NAM linked mandi.",
        "apply": "Register at the e-NAM mandi or on enam.gov.in or the e-NAM app.",
        "docs": "Aadhaar, bank details, mobile number.",
    },
}

# Fill in after verification. Shape: {"Madhya Pradesh": {"KEY": {same fields as above}}}
STATE_SCHEMES: dict = {}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").lower()
    return re.sub(r"[\s\-_.,]+", " ", s).strip()


def _match(query: str, schemes: dict) -> str | None:
    q = _norm(query)
    best, best_len = None, 0
    for key, info in schemes.items():
        for alias in [key, info["name"], *info.get("aliases", [])]:
            a = _norm(alias)
            if a and a in q and len(a) > best_len:
                best, best_len = key, len(a)
    return best


def lookup(query: str, state: str = "") -> dict:
    official_state = geo.normalize_state(state) if state else None
    state_schemes = STATE_SCHEMES.get(official_state or "", {})

    key = _match(query, state_schemes)
    if key:
        info = state_schemes[key]
        scope = official_state
    else:
        key = _match(query, CENTRAL_SCHEMES)
        info = CENTRAL_SCHEMES.get(key) if key else None
        scope = "Central (all India)"

    if not info:
        return {
            "ok": False,
            "error": f"No details stored for '{query}'.",
            "available_central": [v["name"] for v in CENTRAL_SCHEMES.values()],
            "available_state": [v["name"] for v in state_schemes.values()],
            "advice": f"For state schemes, contact the district agriculture office or Kisan Call Centre {KISAN_CALL_CENTRE}.",
        }

    result = {k: v for k, v in info.items() if k != "aliases"}
    result.update({"ok": True, "scope": scope})
    if official_state and not state_schemes:
        result["state_note"] = (
            f"No verified {official_state} state schemes are stored yet. "
            f"Suggest the district agriculture office or Kisan Call Centre {KISAN_CALL_CENTRE} for state schemes."
        )
    return result
