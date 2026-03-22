"""
AI Voice Agent — Customer Service IVR
--------------------------------------
Stack: Twilio · Python Flask · Google Dialogflow CX · ElevenLabs · n8n
Author: Riser Technology Inc.

Architecture:
    Inbound Call → Twilio → Flask (this file) → Dialogflow CX (NLU)
                                               → ElevenLabs (TTS / Ava voice)
                                               → n8n (logging & automation)
"""

import os
import json
import urllib.parse
import requests
from flask import Flask, request, Response
from google.cloud import dialogflowcx_v3 as dialogflow
from google.oauth2 import service_account
from google.protobuf.json_format import MessageToDict
from twilio.twiml.voice_response import VoiceResponse

app = Flask(__name__)

# ---------------------------------------------------------------------------
# Configuration — all sensitive values loaded from environment variables
# ---------------------------------------------------------------------------
ELEVENLABS_API_KEY  = os.environ.get("ELEVENLABS_API_KEY")
VOICE_ID            = os.environ.get("ELEVENLABS_VOICE_ID")
BASE_URL            = os.environ.get("BASE_URL", "https://your-app.onrender.com")
N8N_WEBHOOK_URL     = os.environ.get("N8N_WEBHOOK_URL", "")

# Google Dialogflow CX — update these to match your agent
GCP_PROJECT_ID  = os.environ.get("GCP_PROJECT_ID", "your-gcp-project-id")
GCP_LOCATION    = os.environ.get("GCP_LOCATION", "us-east1")
GCP_AGENT_ID    = os.environ.get("GCP_AGENT_ID", "your-agent-id")

# ---------------------------------------------------------------------------
# Google Cloud authentication — service account JSON stored as env var
# ---------------------------------------------------------------------------
_creds_json = os.environ.get("GOOGLE_CREDENTIALS_JSON")
_credentials = service_account.Credentials.from_service_account_info(
    json.loads(_creds_json),
    scopes=["https://www.googleapis.com/auth/cloud-platform"]
)
session_client = dialogflow.SessionsClient(
    credentials=_credentials,
    client_options={"api_endpoint": f"{GCP_LOCATION}-dialogflow.googleapis.com"}
)

# In-memory store for active call sessions
call_data = {}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def say(response_or_gather, text: str):
    """Play ElevenLabs audio through Twilio instead of built-in TTS."""
    encoded = urllib.parse.quote(text)
    response_or_gather.play(f"{BASE_URL}/audio?text={encoded}")


def detect_intent(session_id: str, text: str):
    """
    Send caller speech to Dialogflow CX and return the agent's response.
    Returns: (reply_text: str, params: dict)
    """
    session_path = session_client.session_path(
        GCP_PROJECT_ID, GCP_LOCATION, GCP_AGENT_ID, session_id
    )
    query_input = dialogflow.QueryInput(
        text=dialogflow.TextInput(text=text),
        language_code="en-US"
    )
    df_response = session_client.detect_intent(
        request={"session": session_path, "query_input": query_input}
    )

    # Extract response text
    texts = []
    for msg in df_response.query_result.response_messages:
        if msg.text:
            texts.extend(msg.text.text)

    # Extract and flatten session parameters
    params = {}
    try:
        raw = MessageToDict(df_response.query_result._pb.parameters)
        for key, value in raw.items():
            if isinstance(value, dict):
                params[key] = value.get("original", value.get("name", str(value)))
            else:
                params[key] = str(value)
    except Exception as e:
        print(f"[WARN] Param extraction error: {e}")

    return " ".join(texts), params


def notify_n8n(call_sid: str, params: dict, queue: str):
    """
    Send call completion data to n8n for downstream automation
    (CRM logging, Google Sheets, email alerts, etc.)
    """
    if not N8N_WEBHOOK_URL:
        return

    # Format date of birth from Dialogflow date struct
    dob_raw = params.get("caller_dob", "Unknown")
    try:
        dob_dict = eval(dob_raw) if isinstance(dob_raw, str) and "{" in dob_raw else {}
        dob = (
            f"{int(dob_dict.get('month',0))}"
            f"/{int(dob_dict.get('day',0))}"
            f"/{int(dob_dict.get('year',0))}"
            if dob_dict else dob_raw
        )
    except Exception:
        dob = dob_raw

    payload = {
        "call_sid":  call_sid,
        "name":      params.get("person", "Unknown"),
        "dob":       dob,
        "reference": params.get("reference_number", "None"),
        "queue":     queue,
        "timestamp": __import__("datetime").datetime.utcnow().isoformat()
    }
    try:
        r = requests.post(N8N_WEBHOOK_URL, json=payload, timeout=5)
        print(f"[n8n] {r.status_code} — {payload}")
    except Exception as e:
        print(f"[n8n] Error: {e}")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/audio")
def audio():
    """
    Text-to-Speech endpoint.
    Twilio calls this URL to fetch ElevenLabs audio for each agent prompt.
    """
    text = request.args.get("text", "")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}"
    headers = {
        "xi-api-key": ELEVENLABS_API_KEY,
        "Content-Type": "application/json"
    }
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}
    }
    r = requests.post(url, json=payload, headers=headers)
    if r.status_code != 200:
        print(f"[ElevenLabs] Error {r.status_code}: {r.text}")
        return Response("TTS error", status=500)
    return Response(r.content, mimetype="audio/mpeg")


@app.route("/voice", methods=["POST"])
def voice():
    """
    Entry point for every inbound call from Twilio.
    Initialises the Dialogflow CX session and plays the opening greeting.
    """
    call_sid = request.form.get("CallSid")
    call_data[call_sid] = {}
    response = VoiceResponse()

    # Initialise Dialogflow CX session with a welcome trigger
    try:
        session_path = session_client.session_path(
            GCP_PROJECT_ID, GCP_LOCATION, GCP_AGENT_ID, call_sid
        )
        query_input = dialogflow.QueryInput(
            text=dialogflow.TextInput(text="hello"),
            language_code="en-US"
        )
        df_response = session_client.detect_intent(
            request={"session": session_path, "query_input": query_input}
        )
        texts = []
        for msg in df_response.query_result.response_messages:
            if msg.text:
                texts.extend(msg.text.text)
        greeting = " ".join(texts) if texts else "Thank you for calling. Please say your full name."
        print(f"[Dialogflow] Greeting: {greeting}")
    except Exception as e:
        print(f"[Dialogflow] Init error: {e}")
        greeting = "Thank you for calling. Please say your full name."

    gather = response.gather(
        input="speech",
        action="/conversation",
        method="POST",
        speech_timeout="auto",
        language="en-US"
    )
    say(gather, greeting)
    return str(response)


@app.route("/conversation", methods=["POST"])
def conversation():
    """
    Handles each turn of the conversation.
    Passes caller speech to Dialogflow CX and plays the response via ElevenLabs.
    Detects call completion and fires the n8n automation webhook.
    """
    call_sid = request.form.get("CallSid")
    speech   = request.form.get("SpeechResult", "").strip()
    response = VoiceResponse()

    # Handle empty speech input
    if not speech:
        gather = response.gather(
            input="speech", action="/conversation",
            method="POST", speech_timeout="auto", language="en-US"
        )
        say(gather, "I'm sorry, I didn't catch that. Could you please repeat?")
        return str(response)

    print(f"[Caller] {speech}")
    reply, params = detect_intent(call_sid, speech)
    print(f"[Dialogflow] {reply} | Params: {params}")

    # Persist collected params across turns
    if params:
        call_data.setdefault(call_sid, {}).update(params)

    # Detect end-of-call routing and fire n8n webhook
    reply_lower = reply.lower()
    if "priority support" in reply_lower:
        notify_n8n(call_sid, call_data.get(call_sid, {}), "priority")
    elif "general support" in reply_lower or "general queue" in reply_lower:
        notify_n8n(call_sid, call_data.get(call_sid, {}), "general")

    if not reply:
        reply = "I'm sorry, I didn't understand. Could you please try again?"

    gather = response.gather(
        input="speech", action="/conversation",
        method="POST", speech_timeout="auto", language="en-US"
    )
    say(gather, reply)
    return str(response)


if __name__ == "__main__":
    app.run(debug=True)
