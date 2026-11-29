export type WebCallResponse = {
  session_id: string;
  public_key: string;
  assistant: Record<string, unknown>;
};

export type SessionResponse = {
  is_booked: boolean;
  confirmed_slot: string | null;
};

async function parseError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) return data.detail.map((d: { msg?: string }) => d.msg).join(", ");
    return res.statusText || "Request failed";
  } catch {
    return res.statusText || "Request failed";
  }
}

async function fetchWebCall(): Promise<WebCallResponse> {
  const res = await fetch("/api/web-call", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

// Config fetched ahead of the click so the call can start immediately.
let prefetched: { promise: Promise<WebCallResponse>; at: number } | null = null;
const PREFETCH_TTL_MS = 2 * 60 * 1000;

export function prefetchWebCall(): void {
  if (prefetched && Date.now() - prefetched.at < PREFETCH_TTL_MS) return;
  const promise = fetchWebCall();
  promise.catch(() => {
    if (prefetched?.promise === promise) prefetched = null;
  });
  prefetched = { promise, at: Date.now() };
}

export async function startWebCall(): Promise<WebCallResponse> {
  const cached = prefetched;
  prefetched = null; // each call needs its own session
  if (cached && Date.now() - cached.at < PREFETCH_TTL_MS) {
    try {
      return await cached.promise;
    } catch {
      // fall through to a fresh request
    }
  }
  return fetchWebCall();
}

export async function getSession(sessionId: string): Promise<SessionResponse> {
  const res = await fetch(`/api/sessions/${sessionId}`);
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}
