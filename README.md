<div align="center">

# 🌾 Krishi Mitra

**A farmer dials a phone number, asks a question in their own language, and gets an answer from live government data.**

No app, no typing, no literacy barrier.

[![CI](https://github.com/namasteyy/Krishi-Mitra/actions/workflows/ci.yml/badge.svg)](https://github.com/namasteyy/Krishi-Mitra/actions/workflows/ci.yml)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-D7FF64)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[Architecture](docs/architecture.md) · [Configuration](docs/configuration.md) · [Deployment](docs/deployment.md) · [Extending](docs/extending.md)

</div>

---

> *Example call (illustrative figures)*
>
> **Farmer** (Marathi): *"नाशिकला आज कांद्याचा भाव काय आहे?"*
> **Kisan Sahayak**: *"आज लासलगाव मंडीत कांद्याचा भाव सुमारे पंधराशे रुपये क्विंटल आहे, ही आजची सरकारी माहिती आहे. अजून कोणत्या पिकाचा भाव हवा आहे?"*

More than 60% of Indians use a voice call as their first interface, not a screen. Krishi Mitra puts an AI
agent behind an ordinary phone number. It listens in real time, works out what the farmer needs, calls
government data sources, and answers aloud in the farmer's language within seconds.

## What it can do

| | |
| --- | --- |
| 📈 **Mandi prices** | Live Agmarknet prices for the farmer's district from data.gov.in, falling back to nearby mandis in the state, with the government MSP. **Never invents a price.** |
| 🌦️ **Weather** | 3-day forecast and rain probability for the district (Open-Meteo) |
| 🏛️ **Government schemes** | PM-KISAN, PMFBY, KCC, PM-KUSUM, PM-KMY, e-NAM and more: benefit, eligibility, how to apply, helplines |
| 🐛 **Crop problems** | Season- and region-aware diagnosis with safe, low-cost steps first, and always a referral to the KVK |
| 🗣️ **Multilingual** | Detects Hindi, Marathi, Gujarati, Punjabi, English and more as the farmer speaks, and replies in the same language with a native voice |
| 🧠 **Remembers callers** | District, crops and language saved per phone number, so repeat callers are never asked twice |

## Highlights

- **Real-time conversation.** The reply streams sentence by sentence. The caller can interrupt (barge-in). A "one moment" clip plays while tools run. Silence is handled politely.
- **Grounded answers.** Gemini calls typed tools over live data. Tools return `ok: false` instead of guesses, and the prompt makes the model say so.
- **India-aware data layer.** 725 districts with Hindi and misspelt names, about 40 crops with regional names, and Agmarknet spelling quirks handled.
- **Free to run.** The default speech provider is Azure AI Speech's free tier: 5 hours of calls a month, permanently. Deepgram and Silk are pluggable alternatives.
- **Secure by default.** Twilio signature validation, an access-coded call-control API, an outbound number allow-list, a non-root container, and phone numbers masked in logs.
- **Well tested.** 41 tests, including a simulated end-to-end call (streaming, marks, barge-in, superseded turns, provider failures). CI runs lint, tests and a Docker build.

## How it works

```mermaid
flowchart LR
    F(["👩‍🌾 Phone call"]) <--> T[Twilio]
    T <-->|"media stream<br/>8 kHz μ-law"| C["Call loop"]
    C <--> S["Speech-to-text<br/>(language detection)"]
    C <--> G["Gemini agent"]
    G <--> X["Tools"]
    X <--> D[("data.gov.in · Open-Meteo<br/>districts · MSP · schemes")]
    C --> V["Text-to-speech<br/>(voice per language)"] --> T
```

See [docs/architecture.md](docs/architecture.md) for the full turn sequence and design decisions.

## Quick start

```bash
git clone https://github.com/namasteyy/Krishi-Mitra.git
cd Krishi-Mitra
python3 -m venv .venv && source .venv/bin/activate
make install
cp .env.example .env        # add your keys; see docs/configuration.md
make dev                    # http://localhost:8000
```

To take real phone calls locally, expose the server with `ngrok http 8000`, set `PUBLIC_HOST`, and point your
Twilio number's voice webhook at `https://<PUBLIC_HOST>/voice/incoming`. See
[docs/deployment.md](docs/deployment.md).

| Command | |
| --- | --- |
| `make dev` | Run with auto-reload |
| `make test` | Run the test suite |
| `make lint` / `make format` | Ruff lint and format |
| `make check` | Everything CI runs |
| `make docker` | Build and run the container |

## Project structure

```
krishi/
├── main.py              # FastAPI app factory
├── config.py            # every setting, from environment variables
├── security.py          # Twilio signatures, access code
├── api/                 # HTTP + WebSocket routes (thin)
│   ├── web.py           #   landing page, health, text/voice chat
│   ├── telephony.py     #   Twilio webhooks, media stream, call control
│   └── static/          #   landing page
├── telephony/           # the live phone call
│   ├── call.py          #   turn-taking, barge-in, streamed replies, silence
│   ├── stream.py        #   Twilio media-stream protocol
│   └── twilio_api.py    #   REST + TwiML helpers
├── speech/              # provider-neutral speech
│   ├── stt.py           #   Azure (language detection) / Deepgram
│   ├── tts.py           #   Azure (voice per language) / Silk
│   ├── audio.py         #   PCM ↔ μ-law, resampling
│   └── phrases.py       #   fixed phrases in 10 languages
├── agent/               # the brain
│   ├── prompts.py       #   system prompt, per caller and channel
│   ├── sessions.py      #   Gemini chat sessions with expiry
│   └── tools.py         #   mandi, weather, schemes, advisory, profile
├── knowledge/           # pure domain data, no network
│   ├── geo.py           #   district → state normalisation
│   ├── crops.py         #   crop aliases + MSP
│   ├── schemes.py       #   central (and state) schemes
│   └── data/districts.json
└── storage/profiles.py  # farmer profiles (SQLite)
tests/                   # mirrors krishi/
docs/                    # architecture, configuration, deployment, extending
```

## Tech stack

**Python 3.13 · FastAPI · asyncio** · Google **Gemini** (streaming tool calls) · **Azure AI Speech** (streaming STT with
continuous language detection, neural TTS) · **Twilio** Voice and Media Streams · data.gov.in **Agmarknet** ·
**Open-Meteo** · SQLite · Docker · GitHub Actions · Ruff · Pytest

## Roadmap

- [ ] Verified state schemes for the pilot states
- [ ] SMS summary after each call (prices and helpline numbers)
- [ ] Missed-call callback number through an Indian telephony provider
- [ ] Handoff to the Kisan Call Centre (1800-180-1551) on request
- [ ] Photo-based disease diagnosis via a WhatsApp link
- [ ] Postgres for profiles when running more than one instance

## Contributing

Pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). Corrections to MSP values, scheme details
and translations are especially valuable: please cite an official source.

## License

[MIT](LICENSE)
