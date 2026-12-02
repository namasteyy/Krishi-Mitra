# Extending Krishi Mitra

## Add a tool

Tools are plain Python functions in `krishi/agent/tools.py`. Gemini reads the **signature and docstring** as
the tool schema, so write them for the model:

```python
def get_fertiliser_stock(district: str, fertiliser: str) -> dict:
    """Check whether a fertiliser (urea, DAP) is in stock at government depots in a district.

    Args:
        district: The farmer's district (e.g. "Indore").
        fertiliser: Fertiliser name in any language (e.g. "DAP", "यूरिया").
    """
    ...
    return {"ok": True, ...}   # or {"ok": False, "error": "..."}: never guess
```

Then add it to `BASE_TOOLS` and write a test with the HTTP call mocked (see `tests/agent/test_tools.py`).

## Add a language

1. Add the locale to `AZURE_LANGUAGES` (max 10 detected at once).
2. Add a voice to `AZURE_DEFAULT_VOICES` in `krishi/speech/tts.py` (check the Azure voice gallery).
3. Add translations to `PHRASES` in `krishi/speech/phrases.py`: `greet_back`, `fillers`, `silence`,
   `error` and `goodbye`. `tests/speech/test_multilingual.py` fails if any are missing.
4. Add crop names in the new language to `aliases` in `krishi/knowledge/crops.py`.
5. Ask a native speaker to review the phrases.

## Add a state scheme

Add an entry under the official state name in `STATE_SCHEMES` (`krishi/knowledge/schemes.py`), with the same
fields as the central schemes. **Only add schemes you have checked on the state agriculture department's
site**, and put the source URL in the pull request.

## Update MSP each season

MSP changes twice a year (kharif around June, rabi around October). Update `MSP` and `MSP_SEASON` in
`krishi/knowledge/crops.py` from the Press Information Bureau release, and link the release in the PR.

## Swap a speech provider

Implement the provider interface documented at the top of `krishi/speech/stt.py` (`start`, `send`, `close`,
calling back `stt_interim` / `stt_final` / `stt_utterance_end` / `stt_closed`) and register it in
`stt.create()`. For TTS, add a branch in `tts._request()` and `tts.sample_rate()`.
