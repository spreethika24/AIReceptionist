import { useEffect, useRef, useState } from "react";
import { getSession, startWebCall } from "./lib/api";
import { resolveVapiConstructor, type VapiClient } from "./lib/vapi";

type Props = {
  onClose: () => void;
};

let activeVapi: VapiClient | null = null;

export default function VoiceAssistant({ onClose }: Props) {
  const vapiRef = useRef<VapiClient | null>(null);
  const [status, setStatus] = useState("Connecting...");
  const [error, setError] = useState("");
  const [muted, setMuted] = useState(false);
  const [bookedSlot, setBookedSlot] = useState("");
  const [callOver, setCallOver] = useState(false);
  const [speaking, setSpeaking] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function startCall() {
      try {
        const data = await startWebCall();
        if (cancelled) return;

        // Daily allows only one call object per page: tear down any leftover one first.
        try {
          activeVapi?.stop();
        } catch {
          // already gone
        }
        activeVapi = null;

        const Vapi = resolveVapiConstructor();
        const vapi = new Vapi(data.public_key);
        vapiRef.current = vapi;
        activeVapi = vapi;

        // Show which startup stage we're in; the receptionist itself starts up on Vapi's side
        // after the room is joined.
        vapi.on("call-start-progress", (p: any) => {
          if (p?.stage === "web-call-creation" && p?.status === "started") {
            setStatus("Setting up your call...");
          } else if (p?.stage === "daily-call-join" && p?.status === "started") {
            setStatus("Joining the voice room...");
          } else if (p?.stage === "audio-processing-setup" && p?.status === "completed") {
            setStatus("Waiting for the receptionist to pick up...");
          }
        });

        vapi.on("call-start", () => {
          setStatus("Call in progress. Speak to the assistant.");
          // check every 2 seconds if the booking got confirmed
          timer = window.setInterval(async () => {
            try {
              const session = await getSession(data.session_id);
              if (session.is_booked && session.confirmed_slot) {
                setBookedSlot(session.confirmed_slot);
              }
            } catch {
              // try again on the next tick
            }
          }, 2000);
        });

        vapi.on("call-end", () => {
          window.clearInterval(timer);
          setCallOver(true);
          setSpeaking(false);
          setStatus("Call ended");
        });

        vapi.on("speech-start", () => {
          setSpeaking(true);
        });
        vapi.on("speech-end", () => setSpeaking(false));

        vapi.on("error", (e: any) => {
          console.error("Vapi error:", e);
          // Vapi can nest the real message several levels deep (e.g. error.message.message), so
          // dig for a string. React crashes the whole page if an object is rendered as text.
          const toText = (value: unknown, depth = 0): string => {
            if (typeof value === "string") return value;
            if (!value || typeof value !== "object" || depth > 4) return "";
            const v = value as Record<string, unknown>;
            for (const key of ["message", "msg", "errorMsg", "error"]) {
              const text = toText(v[key], depth + 1);
              if (text) return text;
            }
            return "";
          };
          const detail = toText(e) || toText(e?.error);
          setError(detail || "Voice connection failed");
        });

        await vapi.start(data.assistant as Parameters<VapiClient["start"]>[0]);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not start the assistant");
      }
    }

    // Defer one tick: StrictMode's throwaway first mount is cleaned up before this fires,
    // so only the real mount ever creates a Vapi/Daily call (and uses the prefetched config).
    const startTimer = window.setTimeout(startCall, 0);

    return () => {
      window.clearTimeout(startTimer);
      cancelled = true;
      window.clearInterval(timer);
      try {
        vapiRef.current?.stop();
      } catch {
        // already gone
      }
      if (activeVapi === vapiRef.current) activeVapi = null;
      vapiRef.current = null;
    };
  }, []);

  function toggleMute() {
    vapiRef.current?.setMuted(!muted);
    setMuted(!muted);
  }

  function endCall() {
    vapiRef.current?.stop();
    setCallOver(true);
    setStatus("Call ended");
  }

  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h3>Voice Booking</h3>

        {!bookedSlot && !error && (
          <div className={`mic ${speaking && !callOver ? "speaking" : ""} ${muted ? "muted" : ""}`}>
            <svg width="36" height="36" viewBox="0 0 24 24" fill="currentColor">
              <path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2z" />
            </svg>
          </div>
        )}

        {error ? (
          <p className="error">{error}</p>
        ) : bookedSlot ? (
          <div>
            <p>Your appointment is confirmed:</p>
            <p>
              <b>{bookedSlot}</b>
            </p>
          </div>
        ) : (
          <p>{muted ? "Microphone muted" : status}</p>
        )}

        <div className="modal-buttons">
          {!callOver && !error && (
            <>
              <button onClick={toggleMute}>{muted ? "Unmute" : "Mute"}</button>
              <button onClick={endCall}>End call</button>
            </>
          )}
          {(callOver || error) && <button onClick={onClose}>Close</button>}
        </div>
      </div>
    </div>
  );
}
