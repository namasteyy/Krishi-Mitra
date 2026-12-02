# Krishi Mitra

Built an end-to-end multilingual voice agent that lets farmers call a phone number and ask questions in Hindi about mandi prices, government schemes, and farming advice — no app, no typing, no literacy barrier.

AI / ML stack I worked with:

a) LLM orchestration with Google Gemini — designed a tool-calling agent with custom function definitions (live mandi price lookup via data.gov.in, structured scheme retrieval) so the model reasons over real data instead of hallucinating.

b) Real-time speech pipeline — Deepgram for streaming STT, Gemini for reasoning, and a TTS layer over WebSockets for sub-second turn-taking.

c) Prompt engineering — crafted a domain-specific system prompt ("Kisan Sahayak") to keep responses grounded, conversational, and culturally aware in Hindi.

d) Telephony integration — Twilio Voice + TwiML with an outbound callback flow, bridging PSTN audio (μ-law 8kHz) to the AI pipeline via audioop resampling.

e) Hindi ↔ English normalization — built a commodity translation layer so Hindi crop names map cleanly to government API schemas.
Engineering: FastAPI · WebSockets · Vercel serverless deployment · async Python.

Built to make AI genuinely useful for the 60%+ of Indians whose first interface is a voice call, not a screen. 🇮🇳
## How it works

```
Farmer's phone ─► Twilio ─► /voice/incoming (TwiML) ─► /voice/stream (WebSocket, 8 kHz μ-law)
                                                          │
          Deepgram streaming STT ◄────────────────────────┤
                 │ final transcript                       │
                 ▼                                        │
          Gemini chat (streamed, tool calls) ── sentences ─► Silk TTS ─► μ-law frames ─► caller
                 │
   get_mandi_prices · get_weather · get_scheme_info · get_crop_advisory · save_farmer_profile
```

- **District aware:** the caller's district is resolved to the official district + state (`krishi/geo.py`, 725 districts, Hindi and misspelt names). It's saved per phone number (`krishi/profiles.py`, SQLite) so repeat callers aren't asked again.
- **Honest prices:** live Agmarknet data from data.gov.in. If the district has no data it falls back to other mandis in the state and says so. If nothing is available it says that and offers the MSP. It never invents a price.
- **Crops:** about 40 crops with Hindi, Roman and some regional names, and MSP values for the current season (`krishi/crops.py`).
- **Schemes:** 8 central schemes with helplines. State schemes plug into `STATE_SCHEMES` in `krishi/schemes.py` once verified.
- **Real-time:** replies stream sentence by sentence, the caller can interrupt the bot, Twilio marks track playback, Deepgram reconnects, and the bot prompts after silence and hangs up after a long silence.
- **Security:** Twilio signature checks on webhooks and the media stream. Outbound calls and tokens need `APP_ACCESS_CODE`, and outbound calls only go to `OUTBOUND_ALLOWED_NUMBERS`.

## Run locally

```bash
git clone https://github.com/namasteyy/Krishi-Mitra.git
cd Krishi-Mitra
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # fill in your keys
uvicorn app:app --reload
```

The app runs at http://localhost:8000. Run the tests with `pytest`.

To test real calls locally, expose the server with a tunnel (for example `ngrok http 8000`). Set `PUBLIC_HOST` to the tunnel hostname, and point your Twilio number's Voice webhook to `https://<PUBLIC_HOST>/voice/incoming` (HTTP POST).

## Deploy

Phone calls keep a WebSocket open for the whole call, and call state lives in memory. **Vercel serverless functions can't do that**, so the web page works there but the phone line won't. Deploy the included `Dockerfile` to a host that runs a long-lived process, such as Render, Railway, Fly.io or a VM:

1. Set the environment variables from `.env.example` on the host.
2. Set `PUBLIC_HOST` to the deployed hostname.
3. In the Twilio console, set the phone number's Voice webhook to `https://<PUBLIC_HOST>/voice/incoming`.
4. Mount persistent storage for `DB_PATH` if the host's disk is temporary, otherwise farmer profiles reset on redeploy.

## Project layout

| Path | What |
| --- | --- |
| `app.py` | FastAPI routes (web, Twilio webhooks, media stream) |
| `krishi/phone.py` | Real-time call loop: STT, turn taking, barge-in, streaming replies |
| `krishi/tools.py` | Tools Gemini can call (mandi, weather, schemes, advisory, profile) |
| `krishi/sessions.py` | System prompt and chat sessions (expire after 1 h idle) |
| `krishi/geo.py`, `krishi/data/districts.json` | District and state normalisation |
| `krishi/crops.py` | Crop names and MSP (**update MSP each season**) |
| `krishi/schemes.py` | Central and state schemes |
| `krishi/profiles.py` | Farmer profiles by phone number |
| `krishi/tts.py`, `krishi/audio.py` | Silk TTS and μ-law conversion |
| `krishi/security.py` | Twilio signature checks and access code |

## Known limitations

- **Languages:** Deepgram `nova-3` understands Hindi and English only, and the Silk voice speaks Hindi. To support Marathi, Telugu, Tamil and other languages, swap in an Indic STT/TTS provider (for example Sarvam or Google Chirp). The prompt already replies in the caller's language.
- **State schemes** are not filled in yet.
- **Crop advice** comes from Gemini with safety rules, not from a verified knowledge base, and it always points farmers to their KVK before they spray chemicals.
