from krishi.knowledge import crops, geo, schemes


def test_district_resolves_state():
    r = geo.resolve_district("Indore")
    assert r == {"district": "Indore", "state": "Madhya Pradesh", "matched": True, "ambiguous": []}


def test_district_hindi_and_misspelling():
    assert geo.resolve_district("इंदौर")["state"] == "Madhya Pradesh"
    assert geo.resolve_district("nasik")["district"] == "Nashik"
    assert geo.resolve_district("Ludhiyana")["district"] == "Ludhiana"
    assert geo.resolve_district("Indore district")["district"] == "Indore"


def test_ambiguous_district_needs_state():
    r = geo.resolve_district("Aurangabad")
    assert set(r["ambiguous"]) >= {"Bihar", "Maharashtra"}
    assert geo.resolve_district("Aurangabad", "Bihar")["state"] == "Bihar"


def test_state_aliases():
    assert geo.normalize_state("MP") == "Madhya Pradesh"
    assert geo.normalize_state("उत्तर प्रदेश") == "Uttar Pradesh"
    assert geo.normalize_state("Orissa") == "Odisha"
    assert geo.normalize_state("Chattisgarh") == "Chhattisgarh"
    assert geo.normalize_state("Atlantis") is None


def test_crop_aliases():
    assert crops.resolve_crop("गेहूं") == "wheat"
    assert crops.resolve_crop("kapas") == "cotton"
    assert crops.resolve_crop("kanda") == "onion"
    assert crops.resolve_crop("gehun ka bhav") == "wheat"
    assert crops.resolve_crop("unobtainium") is None
    assert crops.agmark_names("chana")[0].startswith("Bengal Gram")


def test_msp():
    m = crops.msp_for("गेहूं")
    assert m["msp_per_quintal"] > 2000 and "Rabi" in m["season"]
    assert crops.msp_for("tomato") is None


def test_scheme_matching():
    assert schemes.lookup("PM Kisan")["name"].startswith("Pradhan Mantri Kisan Samman")
    assert schemes.lookup("किसान सम्मान निधि")["ok"]
    assert "Kisan Credit Card" in schemes.lookup("kisan credit card loan")["name"]
    assert "Fasal Bima" in schemes.lookup("fasal bima")["name"]
    assert "KUSUM" in schemes.lookup("solar pump")["name"]


def test_scheme_state_note_and_unknown():
    r = schemes.lookup("pm kisan", "MP")
    assert r["ok"] and "Madhya Pradesh" in r["state_note"]
    miss = schemes.lookup("something else")
    assert not miss["ok"] and miss["available_central"]
