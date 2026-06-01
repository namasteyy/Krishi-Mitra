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
## Run locally

To run the application locally, follow these steps:

1. **Clone the repository and navigate to the project directory:**
   ```bash
   cd "Krishi Mitra"
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables:**
   Copy the example environment file and fill in your API keys:
   ```bash
   cp .env.example .env
   ```

5. **Start the development server:**
   ```bash
   uvicorn app:app --reload
   ```

The application will be accessible at [http://localhost:8000](http://localhost:8000).
