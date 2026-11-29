"""Vapi webhooks — tool calls + call lifecycle events."""

from __future__ import annotations

import hmac
import json
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from src.agent.booking_logic import (
    run_book_appointment,
    run_check_availability,
    run_collect_phone_digits,
)
from src.config import settings
from src.services.session_store import store

router = APIRouter(prefix="/api/vapi", tags=["vapi"])


def verify_secret(x_vapi_secret: str | None = Header(default=None)) -> None:
    """Reject webhook calls that don't carry our shared secret (skipped if none configured)."""
    expected = settings.vapi_webhook_secret
    if not expected:
        return
    if not x_vapi_secret or not hmac.compare_digest(x_vapi_secret, expected):
        raise HTTPException(status_code=401, detail="Invalid webhook secret")


def _extract_args(tool_call: dict[str, Any]) -> dict[str, Any]:
    """Normalize Vapi tool-call argument shapes."""
    if "arguments" in tool_call and isinstance(tool_call["arguments"], dict):
        return tool_call["arguments"]
    if "parameters" in tool_call and isinstance(tool_call["parameters"], dict):
        return tool_call["parameters"]
    fn = tool_call.get("function") or {}
    params = fn.get("arguments") or fn.get("parameters") or {}
    if isinstance(params, str):
        try:
            return json.loads(params)
        except json.JSONDecodeError:
            return {}
    return params if isinstance(params, dict) else {}


def _session_id_from_message(message: dict[str, Any]) -> str | None:
    """Session id set by our backend in the call metadata (trusted source)."""
    call = message.get("call") or {}
    metadata = call.get("metadata") or {}
    return str(metadata["session_id"]) if metadata.get("session_id") else None


def _resolve_session_id(*candidates: Any) -> str | None:
    """Pick the session for a tool call.

    Candidates are tried in order (trusted call metadata first, then the id the LLM
    echoed, which it sometimes garbles). The newest-unbooked-session fallback is only
    used when it is unambiguous, so concurrent callers can never be cross-wired.
    """
    for candidate in candidates:
        if candidate and store.get(str(candidate)):
            return str(candidate)
    open_sessions = [s for s in store.list_sessions() if not s.is_booked]
    if len(open_sessions) == 1:
        print(f"[Vapi] session id not found in {candidates}; using only open {open_sessions[0].session_id}")
        return open_sessions[0].session_id
    return None


def _execute_tool(name: str, args: dict[str, Any], session_id: str | None) -> Any:
    if name == "collect_phone_digits":
        sid = _resolve_session_id(session_id, args.get("session_id"))
        if not sid:
            return {"success": False, "error": "session_id is required"}
        return run_collect_phone_digits(
            session_id=str(sid),
            digits=str(args.get("digits", "")),
            name=str(args.get("name", "")),
            reason=str(args.get("reason", "")),
            restart=bool(args.get("restart", False)),
        )

    if name == "check_availability":
        return run_check_availability(
            preferred_date=args.get("preferred_date"),
            preferred_time=args.get("preferred_time"),
            session_id=_resolve_session_id(session_id, args.get("session_id")),
        )

    if name == "book_appointment":
        sid = _resolve_session_id(session_id, args.get("session_id"))
        if not sid:
            return {"success": False, "error": "session_id is required"}
        result = run_book_appointment(
            session_id=str(sid),
            datetime_iso=str(args.get("datetime_iso", "")),
            duration_minutes=int(args.get("duration_minutes") or 30),
        )
        if isinstance(result, dict) and result.get("success"):
            result["next_step"] = (
                "Say ONE short sentence confirming the day and time, then IMMEDIATELY call the "
                "endCall tool. Do not ask anything else and do not say goodbye yourself."
            )
        return result

    return {"error": f"Unknown tool: {name}"}


def _handle_tool_calls(message: dict[str, Any]) -> dict[str, Any]:
    tool_list = message.get("toolCallList") or []
    results = []

    for tool_call in tool_list:
        tool_call_id = tool_call.get("id") or tool_call.get("toolCallId")
        name = tool_call.get("name") or (tool_call.get("function") or {}).get("name")
        args = _extract_args(tool_call)
        session_id = _session_id_from_message(message)

        print(f"[Vapi] tool-call {name} args={args}")
        result = _execute_tool(str(name), args, session_id)
        results.append(
            {
                "toolCallId": tool_call_id,
                "result": json.dumps(result) if not isinstance(result, str) else result,
            }
        )

    return {"results": results}


@router.post("/webhook", dependencies=[Depends(verify_secret)])
async def vapi_webhook(request: Request) -> dict[str, Any]:
    """
    Single webhook for:
    - tool-calls (must return results)
    - status-update / end-of-call-report (ack only)
    """
    body = await request.json()
    message = body.get("message") or body
    msg_type = message.get("type")

    if msg_type == "tool-calls":
        return _handle_tool_calls(message)

    call = message.get("call") or {}
    call_id = call.get("id")
    metadata = call.get("metadata") or {}
    session_id = metadata.get("session_id")

    if msg_type == "status-update":
        status = message.get("status") or call.get("status")
        print(f"[Vapi] status-update call={call_id} status={status}")
        if session_id:
            store.log(str(session_id), "call_status", f"Call status: {status}", call_id=call_id)
        return {"ok": True}

    if msg_type == "end-of-call-report":
        print(f"[Vapi] end-of-call call={call_id} reason={message.get('endedReason')}")
        if session_id:
            store.log(str(session_id), "call_ended", "Outbound call ended", call_id=call_id)
        return {"ok": True}

    if msg_type == "transcript":
        if message.get("transcriptType") == "final":
            print(f"[Vapi] {message.get('role')}: {message.get('transcript')}")
        return {"ok": True}

    # Ignore other event types
    return {"ok": True}
