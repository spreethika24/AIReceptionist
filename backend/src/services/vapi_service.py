"""Vapi outbound voice calls and browser web sessions."""

from __future__ import annotations

import json
from typing import Any

import httpx

from src.agent.prompts import build_system_prompt, build_web_intake_prompt
from src.config import settings
from src.models.booking import Session


class VapiError(Exception):
    pass


def _server(webhook_url: str) -> dict[str, Any]:
    """Vapi server block; the secret is sent back as the X-Vapi-Secret header."""
    server: dict[str, Any] = {"url": webhook_url}
    if settings.vapi_webhook_secret:
        server["secret"] = settings.vapi_webhook_secret
    return server


def _tool_definitions(webhook_url: str) -> list[dict[str, Any]]:
    """Transient tools that hit our public webhook.

    Kept deliberately small: this list is re-sent with every model request, and the Groq free
    tier allows only 8,000 tokens per minute.
    """

    def fn(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": {"type": "object", "properties": properties, "required": required},
            },
            "server": _server(webhook_url),
        }

    sid = {"type": "string", "description": "session id"}
    return [
        fn(
            "collect_phone_digits",
            "Call EVERY time the patient says phone digits. Server counts them and saves at 10. Follow its message.",
            {
                "session_id": sid,
                "digits": {"type": "string", "description": "only the digits just said"},
                "name": {"type": "string"},
                "reason": {"type": "string"},
                "restart": {"type": "boolean", "description": "true if the patient restarts the number"},
            },
            ["session_id", "digits", "name", "reason"],
        ),
        fn(
            "check_availability",
            "Open slots for a day the patient named.",
            {
                "preferred_date": {"type": "string", "description": 'e.g. "tomorrow", "Friday", "29 November"'},
                "preferred_time": {"type": "string", "description": "optional"},
                "session_id": sid,
            },
            ["preferred_date", "session_id"],
        ),
        fn(
            "book_appointment",
            "Book the slot the patient chose.",
            {
                "session_id": sid,
                "datetime_iso": {"type": "string", "description": "ISO datetime of the chosen slot"},
                "duration_minutes": {"type": "integer"},
            },
            ["session_id", "datetime_iso"],
        ),
        {
            # Hangs up the call. The fixed line below is spoken as it ends, so the patient always
            # hears a thank-you regardless of what the model says.
            "type": "endCall",
            "messages": [
                {
                    "type": "request-start",
                    "content": f"Thank you for calling {settings.clinic_name}. Goodbye!",
                }
            ],
        },
    ]


def build_transient_assistant(
    session: Session,
    webhook_url: str,
    *,
    intake_mode: bool = False,
) -> dict[str, Any]:
    """Inline assistant so tools always point at the current public URL (ngrok)."""
    if intake_mode:
        prompt = build_web_intake_prompt(
            booking_id=session.booking.id,
            session_id=session.session_id,
        )
        first_message = (
            f"Hello! Thank you for contacting {settings.clinic_name}. "
            "I can help you book an appointment. May I have your full name, please?"
        )
    else:
        prompt = build_system_prompt(
            patient_name=session.booking.name,
            patient_phone=session.booking.phone,
            appointment_reason=session.booking.reason,
            booking_id=session.booking.id,
            session_id=session.session_id,
        )
        first_name = session.booking.name.split()[0]
        first_message = (
            f"Hello {first_name}, I'm calling from {settings.clinic_name} "
            f"about your {session.booking.reason} appointment. "
            f"When would you like to come in — which day works for you?"
        )

    return {
        "name": f"{settings.clinic_name} Receptionist",
        "firstMessage": first_message,
        "model": {
            "provider": "groq" if settings.use_groq else "openai",
            "model": settings.llm_model,
            "temperature": 0.2,
            # Vapi's default cap is 250, and a reasoning model spends part of it thinking, which can
            # leave the spoken reply empty. Generous enough to finish; replies stay short via the prompt.
            "maxTokens": 600,
            "messages": [{"role": "system", "content": prompt}],
            "tools": _tool_definitions(webhook_url),
        },
        "transcriber": {
            "provider": "deepgram",
            "model": "nova-2",
            # Indian English model: noticeably better on accented speech than plain "en".
            "language": "en-IN",
            # Vapi drops transcripts under 0.4 confidence by default, which loses short answers
            # like "tomorrow" or "10 AM". Keep them; the prompt handles unclear input.
            "confidenceThreshold": 0.1,
            # By default Vapi discards user speech that repeats the assistant's last words. That
            # swallowed "10 AM" right after the assistant listed "9 AM, 9:30 AM or 10 AM".
            "feedbackFilterEnabled": False,
            # Spoken numbers become digits ("ten AM" -> "10 AM", phone digits).
            "numerals": True,
            # Without smart formatting the transcript has no full stops, so Vapi applies the longer
            # "number" wait: "1 2 3 4 ... 9 0" arrives as ONE turn instead of 7 fragments. Each
            # fragment cost two model requests, which blew through Groq's 8,000 tokens/minute limit.
            "smartFormat": False,
            "keywords": ["tomorrow:2", "today:2", "AM:1", "PM:1"],
        },
        "voice": {
            "provider": "vapi",
            "voiceId": "Elliot",
        },
        # Phone numbers are spoken digit by digit; wait so they reach the model as one turn.
        "startSpeakingPlan": {
            "waitSeconds": 0.6,
            "transcriptionEndpointingPlan": {
                "onPunctuationSeconds": 0.5,
                "onNoPunctuationSeconds": 1.2,
                "onNumberSeconds": 3.0,
            },
        },
        "silenceTimeoutSeconds": 60,
        # If nobody speaks for a few seconds (e.g. the model returned nothing), nudge the caller.
        "messagePlan": {
            "idleTimeoutSeconds": 12,
            "idleMessages": [
                "Are you still there?",
                "I'm still here. Please go ahead whenever you're ready.",
            ],
            "idleMessageMaxSpokenCount": 3,
        },
        "metadata": {
            "session_id": session.session_id,
            "booking_id": session.booking.id,
        },
        "server": _server(webhook_url),
        "serverMessages": [
            "tool-calls",
            "status-update",
            "end-of-call-report",
            "transcript",
        ],
    }


async def create_outbound_call(session: Session) -> dict[str, Any]:
    """Place an outbound AI call to the patient's phone."""
    if not settings.has_vapi:
        raise VapiError(
            "Vapi is not configured. Set VAPI_API_KEY, VAPI_PHONE_NUMBER_ID in .env. "
            "VAPI_ASSISTANT_ID is optional when using transient assistants."
        )

    if not settings.public_base_url:
        raise VapiError(
            "PUBLIC_BASE_URL is empty. Start ngrok and set PUBLIC_BASE_URL=https://xxxx.ngrok-free.app"
        )

    webhook_url = f"{settings.public_base_url.rstrip('/')}/api/vapi/webhook"

    payload: dict[str, Any] = {
        "phoneNumberId": settings.vapi_phone_number_id,
        "customer": {
            "number": session.booking.phone,
            "name": session.booking.name,
        },
        "metadata": {
            "session_id": session.session_id,
            "booking_id": session.booking.id,
        },
    }

    if settings.vapi_use_saved_assistant and settings.vapi_assistant_id:
        payload["assistantId"] = settings.vapi_assistant_id
        payload["assistantOverrides"] = {
            "variableValues": {
                "patientName": session.booking.name,
                "patientPhone": session.booking.phone,
                "appointmentReason": session.booking.reason,
                "bookingId": session.booking.id,
                "sessionId": session.session_id,
                "clinicName": settings.clinic_name,
            },
            "server": _server(webhook_url),
        }
    else:
        payload["assistant"] = build_transient_assistant(session, webhook_url, intake_mode=False)

    headers = {
        "Authorization": f"Bearer {settings.vapi_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post("https://api.vapi.ai/call", headers=headers, json=payload)

    if response.status_code >= 400:
        raise VapiError(f"Vapi call failed ({response.status_code}): {response.text}")

    data = response.json()
    print(
        f"[Vapi] Outbound call created: "
        f"{json.dumps({'id': data.get('id'), 'status': data.get('status')})}"
    )
    return data


def build_web_call_payload(session: Session, *, intake_mode: bool = True) -> dict[str, Any]:
    """
    Payload for browser Web SDK (@vapi-ai/web).
    Frontend uses public key + assistant config — no PSTN / Twilio needed.
    """
    if not settings.vapi_public_key.strip():
        raise VapiError(
            "VAPI_PUBLIC_KEY missing. In Vapi Dashboard → API Keys, copy the Public Key."
        )
    if not settings.public_base_url.strip():
        raise VapiError(
            "PUBLIC_BASE_URL empty. Run ngrok http 8000 and set PUBLIC_BASE_URL in .env"
        )

    webhook_url = f"{settings.public_base_url.rstrip('/')}/api/vapi/webhook"
    assistant = build_transient_assistant(session, webhook_url, intake_mode=intake_mode)

    return {
        "public_key": settings.vapi_public_key.strip(),
        "assistant": assistant,
        "session_id": session.session_id,
        "booking_id": session.booking.id,
        "caller_display_name": settings.clinic_name,
        "caller_subtitle": "Voice receptionist",
    }
