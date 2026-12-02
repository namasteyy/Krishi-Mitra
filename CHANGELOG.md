# Changelog

## 0.2.0

### Added
- Multilingual calls with Azure AI Speech: continuous language detection, a neural voice per language, and
  fixed phrases in 10 languages.
- District → state normalisation for 725 districts. Farmer profiles by phone number.
- MSP for 18 crops, about 40 crops with regional names, and 8 central schemes with helplines.
- Barge-in, sentence-level streaming, playback tracking with Twilio marks, and STT restart.
- Twilio signature validation, access-coded call API, outbound allow-list.
- Layered package structure, docs, CI, Docker image, 41 tests.

### Fixed
- Mandi tool no longer returns invented prices when data is missing.
- Calls are actually hung up after long silence (the `stop` event never ended the call).
- Web endpoints no longer block live calls; chat sessions no longer leak memory.

## 0.1.0

- First version: Hindi phone assistant with Deepgram, Gemini, Silk and Twilio.
