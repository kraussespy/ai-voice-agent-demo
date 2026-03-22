# AI Voice Agent — Customer Service IVR Demo

A production-grade AI voice agent that handles inbound phone calls using natural language understanding and human-sounding AI voice synthesis.

## Architecture

```
Inbound Call
     │
     ▼
  Twilio          ← Telephony / phone number
     │
     ▼
Flask (Render)    ← Webhook middleware (this repo)
     │
     ├──► Dialogflow CX   ← Conversational AI / NLU (Google Cloud)
     │
     ├──► ElevenLabs      ← AI voice synthesis (Text-to-Speech)
     │
     └──► n8n             ← Workflow automation (logging, alerts, CRM)
              │
              ├──► Google Sheets  (call log)
              └──► Gmail          (real-time alerts)
```

## What It Does

1. **Caller dials** a Twilio number
2. **Ava** (ElevenLabs AI voice) greets the caller
3. **Dialogflow CX** manages the conversation — collecting name, date of birth, and reference number
4. Based on whether a reference number is provided, the caller is routed to:
   - **Priority support queue** (reference number provided)
   - **General support queue** (no reference number)
5. **n8n** automatically logs the call data to Google Sheets and sends a Gmail alert

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Telephony | Twilio Programmable Voice |
| Middleware | Python Flask + Gunicorn |
| Conversational AI | Google Dialogflow CX |
| Voice Synthesis | ElevenLabs (eleven_multilingual_v2) |
| Workflow Automation | n8n |
| Logging | Google Sheets |
| Alerts | Gmail |
| Cloud Deployment | Render |
| Auth | Google Cloud Service Account (IAM) |

## Prerequisites

- [Twilio account](https://twilio.com) with a phone number
- [Google Cloud account](https://cloud.google.com) with Dialogflow CX agent created
- [ElevenLabs account](https://elevenlabs.io) (Creator plan for commercial use)
- [n8n account](https://n8n.io) with webhook + Google Sheets + Gmail workflow
- [Render account](https://render.com) for deployment

## Environment Variables

Set the following in your deployment environment (Render, Railway, etc.):

| Variable | Description |
|----------|-------------|
| `ELEVENLABS_API_KEY` | ElevenLabs API key |
| `ELEVENLABS_VOICE_ID` | ElevenLabs voice ID (e.g. Ava) |
| `GOOGLE_CREDENTIALS_JSON` | Full JSON content of GCP service account key |
| `GCP_PROJECT_ID` | Google Cloud project ID |
| `GCP_LOCATION` | Dialogflow CX agent location (e.g. `us-east1`) |
| `GCP_AGENT_ID` | Dialogflow CX agent UUID |
| `BASE_URL` | Public URL of your deployed app |
| `N8N_WEBHOOK_URL` | n8n production webhook URL |

## Dialogflow CX Agent Setup

Your Dialogflow CX agent should include:

**Pages:**
- Start Page → Collect Name → Collect DOB → Collect Reference → Confirm and Route

**Intents:**
- `provide_info` — captures caller name (@sys.person)
- `provide_reference` — captures reference number (@sys.number-integer)
- `no_reference` — handles callers without a reference number

**Parameters:**
- `person` — caller name
- `caller_dob` — date of birth (@sys.date)
- `reference_number` — case/reference number

**Routing:**
- Reference provided → "Transferring you to priority support now."
- No reference → "Transferring you to general support now."

## Local Development

```bash
# Clone the repo
git clone https://github.com/YOUR_USERNAME/ai-voice-agent-demo.git
cd ai-voice-agent-demo

# Install dependencies
pip install -r requirements.txt

# Set environment variables (create a .env file or export manually)
export ELEVENLABS_API_KEY=your_key
export ELEVENLABS_VOICE_ID=your_voice_id
# ... etc

# Run locally
python app.py

# Expose locally with ngrok for Twilio webhook testing
ngrok http 5000
```

Point your Twilio phone number's Voice webhook to:
```
https://your-ngrok-url.ngrok.io/voice
```

## Deployment (Render)

1. Push this repo to GitHub
2. Create a new **Web Service** on Render
3. Connect your GitHub repo
4. Set all environment variables in Render dashboard
5. Deploy — Render will use the `Procfile` automatically

## n8n Workflow

The n8n workflow receives a POST request to `/webhook/call-complete` with:

```json
{
  "call_sid": "CA...",
  "name": "John Smith",
  "dob": "9/1/1999",
  "reference": "12345",
  "queue": "priority",
  "timestamp": "2026-03-21T23:35:19.964736"
}
```

Connect this to Google Sheets (Append Row) and Gmail (Send Email) nodes for automatic logging and alerts.

## Project Structure

```
ai-voice-agent-demo/
├── app.py          # Main Flask application
├── requirements.txt
├── Procfile        # Render/Gunicorn config
└── README.md
```

## Author

Built by **Riser Technology Inc.**
[riserai.ai](https://riserai.ai)
