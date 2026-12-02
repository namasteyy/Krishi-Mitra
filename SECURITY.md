# Security

## Reporting a vulnerability

Please don't open a public issue. Use GitHub's
[private vulnerability reporting](https://github.com/namasteyy/Krishi-Mitra/security/advisories/new) instead.

## What is protected

- Twilio webhooks and the media-stream WebSocket are rejected unless `X-Twilio-Signature` is valid.
- Endpoints that cost money (outbound calls, voice tokens, call status) need `X-Access-Code`, and are disabled
  when `APP_ACCESS_CODE` is unset.
- Outbound calls can only dial numbers in `OUTBOUND_ALLOWED_NUMBERS`.
- Phone numbers are masked in logs. Farmer profiles hold only district, state, crops, language and an optional name.
- The container runs as a non-root user.

## Operator responsibilities

- Keep `.env` out of version control and rotate keys if they leak.
- Farmer profiles are personal data under India's DPDP Act 2023. Tell callers that details are remembered, and
  delete a profile when asked.
