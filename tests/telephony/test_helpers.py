from krishi.telephony import call, stream


def test_split_sentences_merges_short_pieces():
    done, rest = call.split_sentences("Ji haan. Indore mandi mein gehun ka bhav 2500 rupaye hai. Aur")
    assert done == ["Ji haan. Indore mandi mein gehun ka bhav 2500 rupaye hai."]
    assert rest == "Aur"
    done, rest = call.split_sentences("आज इंदौर मंडी में गेहूं का भाव पच्चीस सौ है। कल")
    assert len(done) == 1 and rest == "कल"


def test_caller_from_webhook():
    assert stream.caller_from_webhook({"Direction": "inbound", "From": "+91999", "To": "+1555"}) == "+91999"
    assert (
        stream.caller_from_webhook({"Direction": "outbound-api", "From": "+1555", "To": "+91999"}) == "+91999"
    )
    assert stream.caller_from_webhook({"Direction": "inbound", "From": "client:farmer_browser"}) == ""
