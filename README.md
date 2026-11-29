# AI Receptionist

A voice receptionist for a dental clinic. A patient clicks a button on the web page, talks to an AI
assistant, and the assistant collects their name, reason for visit and phone number, offers open
appointment times, books the slot, and hangs up with a thank-you.

Bookings are written to **Google Calendar** and logged in a **Google Sheet**.

```
Browser (React)  ──voice──▶  Vapi  ──▶  Groq LLM (decides what to say / which tool to call)
      │                        │
      │                        └── tool calls ──▶  ngrok  ──▶  FastAPI backend ──▶ Google Calendar + Sheets
      └── polls the backend to show "Your appointment is confirmed"
```

## What's in the box

| Folder | What it is |
|---|---|
| `backend/` | FastAPI server: webhook for Vapi tool calls, booking logic, Google integrations, tests |
| `frontend/` | React + Vite page with the "Voice Booking" button and call modal |

## The call flow

1. Greets the caller and asks for their **name**, then thanks them by name and asks the **reason**.
2. Asks for a **10-digit mobile number**. Digits arrive in fragments over voice, so the server counts
   them (`collect_phone_digits`) and saves the patient automatically at 10 digits.
3. Asks **"Which day works for you?"** and accepts "today", "tomorrow", a weekday or a date.
4. Reads out up to 3 open times from Google Calendar.
5. When the caller names a time, it **books that slot immediately** (no extra "shall I go ahead?").
6. Says the confirmed day and time, then hangs up with *"Thank you for calling … Goodbye!"*.

## Requirements

- Python 3.11 or newer
- Node.js 18 or newer
- A [Vapi](https://vapi.ai) account **with credit** (voice calls are billed from the wallet)
- A [Groq](https://console.groq.com) API key (free tier works, see *Limits* below)
- [ngrok](https://ngrok.com/download) **version 3.30.0 or newer**, so Vapi can reach your local webhook
- A Google Cloud service account for Calendar and Sheets (optional, see below)

## Setup

### 1. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env      # then fill in .env
```

### 2. Frontend

```powershell
cd frontend
npm install
```

### 3. Configure `backend/.env`

| Variable | What to put |
|---|---|
| `PUBLIC_BASE_URL` | Your ngrok HTTPS URL, no trailing slash |
| `LLM_PROVIDER` | `groq` |
| `GROQ_API_KEY` | Your Groq key |
| `GROQ_MODEL` | `openai/gpt-oss-120b` |
| `VAPI_PUBLIC_KEY` | Vapi dashboard → API Keys → **Public Key** (used by the browser) |
| `VAPI_WEBHOOK_SECRET` | Optional random string; Vapi sends it as `X-Vapi-Secret` |
| `GOOGLE_SERVICE_ACCOUNT_PATH` | `./credentials/google-service-account.json` |
| `GOOGLE_CALENDAR_ID` | The calendar's ID (Calendar settings → Integrate calendar) |
| `GOOGLE_SHEET_ID` | The part of the sheet URL between `/d/` and `/edit` |
| `CLINIC_NAME`, `CLINIC_OPEN_HOUR`, `CLINIC_CLOSE_HOUR`, `APPOINTMENT_DURATION_MINUTES` | Clinic details and hours (24-hour clock, India time) |

`VAPI_API_KEY` and `VAPI_PHONE_NUMBER_ID` are only needed for **outbound phone calls**, not for the
browser voice page.

> This project uses the `openai/gpt-oss-120b` model on Groq. Make sure `GROQ_MODEL` is set to it in
> `.env`.

### 4. Google Calendar and Sheets (optional)

Without credentials the app still runs, but logs `MOCK` lines and writes nothing to Google.

1. In Google Cloud, enable the **Google Calendar API** and **Google Sheets API**.
2. Create a **service account**, create a JSON key, and save it as
   `backend/credentials/google-service-account.json`. Treat it as a secret.
3. Share your **calendar** with the service account's email, with *Make changes to events*.
4. Share your **Google Sheet** with the same email as **Editor**. Bookings go to `Sheet1`
   (columns: Timestamp, Name, Phone, Reason, Confirmed Slot, Booking ID).

## Running it

You need three terminals.

**Terminal 1: backend**

```powershell
cd backend
.venv\Scripts\python.exe -m uvicorn src.main:app --port 8000
```

**Terminal 2: frontend**

```powershell
cd frontend
npm run dev
```

**Terminal 3: tunnel** (run from any folder, and use the full path if `ngrok` is an old version)

```powershell
ngrok http 8000
```

Copy the `https://…` forwarding URL into `PUBLIC_BASE_URL` in `backend/.env`, and **restart the
backend**, because it reads `.env` only at startup. Then open <http://localhost:5173> and click the
voice button.

Keep the ngrok terminal open. Without it Vapi cannot reach the backend and the assistant says it
had "trouble saving".

### Checking that it's healthy

- <http://localhost:8000/health> shows which services are configured and the public URL.
- `https://<your-ngrok-url>/health` should return the same JSON. A 502 means ngrok points at the wrong port.
- <http://localhost:8000/docs> is the interactive API documentation.
- <http://127.0.0.1:4040> is ngrok's request inspector.
- The backend log shows each call: `[Vapi] user: …`, `[Vapi] assistant: …`, `[tool] …`, `[Calendar] Created event …`.

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/web-call` | Start a browser voice session (returns the Vapi public key and assistant) |
| `GET` | `/api/sessions/{id}` | Booking status, polled by the page |
| `POST` | `/api/vapi/webhook` | Vapi tool calls and call events |
| `POST` | `/api/sessions`, `/api/chat` | Text-chat booking flow (no voice) |
| `POST` | `/api/call`, `/api/sessions/{id}/call` | Outbound phone call (needs `VAPI_API_KEY` and a phone number) |
| `GET` | `/health` | Status and configuration summary |

The assistant has four tools: `collect_phone_digits`, `check_availability`, `book_appointment` and
`endCall`.

## Tests and linting

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src scripts tests
```

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Page goes blank, or the voice never starts | Check the modal text. **"Wallet Balance is … Purchase More Credits"** means your Vapi account is out of credit: add credit at <https://dashboard.vapi.ai>. |
| "Trouble saving the number" / assistant says nothing after the number | ngrok is not running, or `PUBLIC_BASE_URL` is wrong. Test `https://<ngrok-url>/health`. |
| ngrok: `ERR_NGROK_121` "agent version too old" | Install the latest ngrok from <https://ngrok.com/download> and run it by its full path. The winget package can be outdated. |
| ngrok: `ERR_NGROK_3200` "endpoint is offline" | The tunnel isn't running. Start `ngrok http 8000`. |
| ngrok 502 "failed to connect to localhost:80" | You started ngrok without the port. Use `ngrok http 8000`. |
| "The system encountered an issue", or the assistant goes silent mid-call | Groq's free tier allows about 8,000 tokens per minute, and a busy call can exceed it (HTTP 429). Wait a minute and retry, or use a paid Groq plan. |
| Call ends with `did-not-receive-customer-audio` | The browser isn't sending microphone audio. Allow the mic in the address bar and reload. |
| Calendar/Sheet not updating | Share both with the service account's email as an editor, and check the IDs in `.env`. |
| A change to `.env` or the prompt has no effect | Restart the backend. Changes only apply to **new** calls. |

## Limits worth knowing

- **Groq free tier:** 8,000 tokens per minute per model. The prompt and tool list are kept small for this reason.
- **Vapi:** each web call uses wallet credit, and calls stop working at a negative balance.
- **ngrok free URLs** may change when you restart ngrok. Update `PUBLIC_BASE_URL` and restart the backend if so.
- Phone numbers are assumed to be Indian (`+91`) unless a full international number is given.

## Security

Never commit `backend/.env` or `backend/credentials/`. They hold your API keys and the Google
service-account key, and both are already in `.gitignore`. If a key is shown in a screenshot or
chat, rotate it.
