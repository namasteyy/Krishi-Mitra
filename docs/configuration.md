# Configuration

All settings are environment variables, read once at startup by `krishi/config.py`. Copy `.env.example` to
`.env` for local development. Never commit `.env`.

## Required

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Google Gemini, the conversation model |
| `AZURE_SPEECH_KEY` | Azure AI Speech, listening and speaking (or configure Deepgram/Silk below) |
| `DATAGOV_API_KEY` | data.gov.in, live mandi prices (free key) |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER` | Phone line |
| `PUBLIC_HOST` | Hostname Twilio reaches the server on, without `https://` |
| `APP_ACCESS_CODE` | Shared secret for the call-control API. Those endpoints are disabled when unset |

## Speech

| Variable | Default | Purpose |
| --- | --- | --- |
| `STT_PROVIDER` | `azure` if `AZURE_SPEECH_KEY` is set, else `deepgram` | Speech recognition provider |
| `TTS_PROVIDER` | `azure` if `AZURE_SPEECH_KEY` is set, else `silk` | Voice provider |
| `AZURE_SPEECH_REGION` | `centralindia` | Region of the Azure Speech resource |
| `AZURE_LANGUAGES` | `hi-IN,en-IN,mr-IN,gu-IN,pa-IN` | Languages to detect (max 10; fewer is more accurate) |
| `AZURE_VOICES` | — | Voice overrides, e.g. `hi-IN=hi-IN-MadhurNeural,ta-IN=ta-IN-ValluvarNeural` |
| `AZURE_SILENCE_MS` | `800` | Silence that ends an utterance |
| `TTS_SCRIPT` | `native` with Azure, `roman` with Silk | Script the voice reads: `native` or Roman-script Hindi |
| `DEEPGRAM_API_KEY` | — | Deepgram STT; also used by the `/api/voice` web endpoint |
| `DEEPGRAM_MODEL` / `DEEPGRAM_LANGUAGE` | `nova-3` / `multi` | Deepgram model and language |
| `SILK_ENDPOINT`, `SILK_API_KEY`, `SILK_VOICE_ID`, `SILK_SAMPLE_HZ` | —, —, `muga`, `24000` | Silk TTS |
| `GEMINI_MODEL` | `gemini-flash-latest` | Gemini model ID |

## Telephony and security

| Variable | Default | Purpose |
| --- | --- | --- |
| `OUTBOUND_ALLOWED_NUMBERS` | — | Comma-separated E.164 numbers the callback may dial. The first is the default |
| `TWILIO_VALIDATE_SIGNATURE` | `true` | Verify `X-Twilio-Signature` on webhooks and the media stream (skipped when no auth token is set) |
| `TWILIO_API_KEY`, `TWILIO_API_SECRET`, `TWILIO_TWIML_APP_SID` | — | Only for the browser-calling token endpoint |

## Call behaviour

| Variable | Default | Purpose |
| --- | --- | --- |
| `BARGE_IN_ENABLED` | `true` | Let callers interrupt the bot |
| `BARGE_IN_MIN_WORDS` | `2` | Words needed to interrupt (higher = fewer false interruptions) |
| `THINKING_FILLER_DELAY` | `1.5` | Seconds before playing a "one moment" clip |
| `SILENCE_PROMPT_SECONDS` | `15` | Silence before asking "are you there?" |
| `SILENCE_HANGUP_SECONDS` | `45` | Silence before saying goodbye and hanging up |
| `SESSION_TTL_SECONDS` | `3600` | Idle time before a chat session is discarded |

## Storage and logging

| Variable | Default | Purpose |
| --- | --- | --- |
| `DB_PATH` | `./krishi.db` (`/data/krishi.db` in Docker) | SQLite file for farmer profiles |
| `LOG_LEVEL` | `INFO` | Python log level. Logs mask phone numbers to the last 4 digits |
