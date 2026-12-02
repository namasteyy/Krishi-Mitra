# Architecture

Krishi Mitra turns an ordinary phone call into a conversation with an AI agent that has access to live,
government-sourced data. Everything runs in one async Python process (FastAPI + asyncio).

## Components

```mermaid
flowchart LR
    farmer(["👩‍🌾 Farmer's phone"]) <-->|PSTN| twilio[Twilio Voice]
    twilio -->|webhook| incoming["/voice/incoming<br/>TwiML"]
    twilio <-->|"WebSocket<br/>8 kHz μ-law"| stream["/voice/stream"]

    subgraph app["Krishi Mitra (FastAPI)"]
        stream --> call["telephony.Call<br/>turn-taking · barge-in · silence"]
        call <--> stt["speech.stt<br/>Azure / Deepgram"]
        call <--> agent["agent.sessions<br/>Gemini chat"]
        call --> tts["speech.tts<br/>Azure / Silk"]
        agent --> tools["agent.tools"]
        tools --> knowledge["knowledge<br/>districts · crops · MSP · schemes"]
        tools --> profiles[("storage.profiles<br/>SQLite")]
    end

    tools -->|HTTPS| agmark[(data.gov.in<br/>Agmarknet)]
    tools -->|HTTPS| meteo[(Open-Meteo)]
```

| Layer | Package | Responsibility |
| --- | --- | --- |
| HTTP | `krishi/api` | Routes only. Validates requests, then delegates. No business logic. |
| Telephony | `krishi/telephony` | One `Call` object per live call. Owns turn-taking and audio pacing. |
| Speech | `krishi/speech` | Provider-neutral STT/TTS interfaces, audio conversion, fixed phrases. |
| Agent | `krishi/agent` | System prompt, Gemini chat sessions and the tools the model can call. |
| Knowledge | `krishi/knowledge` | Pure, testable domain data: district → state, crop aliases, MSP, schemes. |
| Storage | `krishi/storage` | Farmer profiles keyed by phone number. |

Dependencies point downward only: `api → telephony → speech/agent → knowledge/storage`. The knowledge layer
makes no network calls and is fully unit-tested.

## A single turn

```mermaid
sequenceDiagram
    participant F as Farmer
    participant T as Twilio
    participant C as Call
    participant S as STT
    participant G as Gemini
    participant X as Tools
    participant V as TTS

    F->>T: "Indore mein gehun ka bhav?"
    T->>C: media frames (20 ms each)
    C->>S: audio
    S-->>C: interim words (barge-in check)
    S-->>C: final + language (hi-IN)
    C->>G: utterance (streamed request)
    Note over C: no text after 1.5 s → play cached "one moment" clip
    G->>X: get_mandi_prices("गेहूं", "Indore")
    X-->>G: Agmarknet records + MSP
    G-->>C: text chunks
    loop each sentence
        C->>V: sentence, voice for hi-IN
        V-->>C: PCM chunks
        C->>T: μ-law frames, then a "mark"
    end
    T-->>C: mark echoed = caller heard it
```

## Key design decisions

**Sentence-level streaming.** Gemini's reply is streamed and cut at sentence boundaries. Each sentence is
spoken as soon as it is complete, so the caller hears the start of the answer while the rest is generated.

**Playback tracking with marks.** Audio is sent to Twilio faster than real time. A Twilio `mark` after each
sentence tells us when the caller has actually heard it. That drives the "bot is speaking" state,
barge-in, and the silence timers.

**Barge-in.** Caller audio is always forwarded to STT, even while the bot talks. When at least
`BARGE_IN_MIN_WORDS` interim words arrive during playback, the bot sends `clear`, cancels the turn and
listens. Requiring two words filters out line echo and coughs.

**Honest data.** Tools return `ok: false` rather than plausible-looking numbers. The prompt tells the model to
say so and offer an alternative (MSP, Kisan Call Centre). Mandi lookup goes from district, to other mandis in
the state, to "no data".

**Provider-neutral speech.** `speech.stt` and `speech.tts` hide the provider. Azure is the default because
its free tier is permanent and covers most Indian languages. Deepgram and Silk remain as drop-in alternatives.

**Language as state.** The STT detects the language per utterance. The `Call` keeps the current language,
picks the matching voice and fixed phrases, tells Gemini explicitly (Hindi and Marathi share a script), and
saves it to the caller's profile.

**Blocking SDKs off the loop.** Gemini, Twilio REST, Azure start/stop and HTTP tool calls run in worker
threads, so one slow request never stalls the audio of other calls.

## Failure handling

| Failure | Behaviour |
| --- | --- |
| STT connection drops | Restarted up to twice, then an apology in the caller's language and a hangup |
| TTS request fails before any audio | Call redirected to Twilio's Polly Hindi voice for that reply, then the stream reconnects with history intact |
| Gemini error | Spoken apology, the call continues |
| Price API down or empty | Says so and offers MSP; never invents a price |
| 15 s silence / 45 s silence | Asks if the caller is still there / says goodbye and hangs up |
| Outbound call reaches voicemail | Hung up immediately (answering-machine detection) |

## Scaling notes

The process holds call state in memory, so run **one process per instance** and scale horizontally behind a
load balancer that supports WebSockets. Each call is pinned to one instance for its lifetime. For more than
one instance, move `storage.profiles` to Postgres (the module exposes only `get`, `save` and `record_call`).
