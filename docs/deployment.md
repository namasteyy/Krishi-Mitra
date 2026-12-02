# Deployment

A phone call holds a WebSocket open for its whole duration, and call state lives in memory. Deploy to a
platform that runs a **long-lived process**: Render, Railway, Fly.io, Google Cloud Run (with a session
affinity and a high request timeout) or a VM.

> **Vercel serverless functions cannot hold the media-stream WebSocket.** `vercel.json` is kept for hosting the
> landing page and HTTP endpoints only; the phone line will not work there.

## 1. Get the keys

| Service | Where | Cost |
| --- | --- | --- |
| Gemini | [aistudio.google.com](https://aistudio.google.com/apikey) | Free tier available |
| Azure AI Speech | Azure portal → create **Speech** resource → tier **Free F0**, region **Central India** → Keys and Endpoint | Free: 5 h STT + 0.5M TTS characters per month |
| data.gov.in | [data.gov.in](https://data.gov.in) → sign up → My Account → API key | Free |
| Twilio | [console.twilio.com](https://console.twilio.com) → buy a voice-capable number | Pay as you go |

## 2. Run the container

```bash
docker build -t krishi-mitra .
docker run -d -p 8000:8000 --env-file .env -v krishi-data:/data krishi-mitra
```

The image runs as a non-root user, exposes `/healthz` for health checks, and stores farmer profiles in the
`/data` volume. Mount persistent storage there, or profiles reset on every deploy.

## 3. Point Twilio at it

1. Set `PUBLIC_HOST` to the deployed hostname (e.g. `krishi-mitra.onrender.com`).
2. In the Twilio console, open the phone number and set **A call comes in** → Webhook →
   `https://<PUBLIC_HOST>/voice/incoming`, method `HTTP POST`.
3. Call the number. You should hear the greeting within about a second.

## 4. Verify

```bash
curl https://<PUBLIC_HOST>/healthz
# {"ok":true,"active_calls":0,"chat_sessions":0,"stt":"azure","tts":"azure"}
```

Test the outbound callback (the number must be in `OUTBOUND_ALLOWED_NUMBERS`):

```bash
curl -X POST https://<PUBLIC_HOST>/api/call/outbound -H "X-Access-Code: $APP_ACCESS_CODE"
```

## Local development with a real phone

```bash
make dev
ngrok http 8000
```

Set `PUBLIC_HOST` to the ngrok hostname, restart `make dev`, and point the Twilio webhook at it as in step 3.

## Production checklist

- [ ] `APP_ACCESS_CODE` is a long random string and `OUTBOUND_ALLOWED_NUMBERS` is set
- [ ] `TWILIO_VALIDATE_SIGNATURE` is `true` (the default) and `PUBLIC_HOST` matches the Twilio webhook host exactly
- [ ] `/data` is on persistent storage
- [ ] MSP values in `krishi/knowledge/crops.py` match the current season
- [ ] Azure usage alerts are set in the portal (the free tier stops at its monthly limit)
