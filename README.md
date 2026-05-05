# CampaignMind

Turn a marketing brief into audience insights, a content calendar, still creatives (stories and carousels), and short-form reel videos. The UI walks through brief → audience → calendar → generation; the API orchestrates LLMs and media providers configured in your environment.

## Stack

- **Frontend:** React (Vite), TypeScript, Tailwind — `campaignmind/frontend/`
- **Backend:** FastAPI (Python), SSE for reel progress — `campaignmind/backend/`

## Prerequisites

- Python 3.11+ (3.14 works if your deps install cleanly)
- Node.js 18+ for the frontend
- **ffmpeg** and **ffprobe** on your `PATH` (used for cheap reel previews and muxing)

## Setup

### 1. API keys

Copy the template and fill in values (never commit `.env`):

```bash
cp campaignmind/backend/.env.example campaignmind/backend/.env
```

You need at least one LLM path (**Anthropic** and/or **OpenAI**) for audience, calendar, and scripts. Image and reel features need the keys you plan to use (see `.env.example` comments).

### 2. Backend

```bash
cd campaignmind/backend
python3 -m pip install -r requirements.txt
python3 run.py
```

Default URL: **http://127.0.0.1:8001** — interactive docs at **http://127.0.0.1:8001/docs**.

Port and host can be overridden with `CAMPAIGNMIND_PORT` and `CAMPAIGNMIND_HOST` in `.env`.

### 3. Frontend

From the repository root:

```bash
npm --prefix campaignmind/frontend install
npm --prefix campaignmind/frontend run dev -- --host 127.0.0.1 --port 5173
```

Open **http://127.0.0.1:5173**. The dev server proxies `/api` and `/uploads` to `http://127.0.0.1:8001`. If your API runs elsewhere, set `VITE_API_PROXY_TARGET` (see `campaignmind/frontend/.env.example`) or use a `.env.local` file next to the Vite config.

### 4. Production build (optional)

```bash
npm --prefix campaignmind/frontend run build
```

Static output is under `campaignmind/frontend/dist/`. Serve it behind any static host and point API calls at your deployed backend (or configure your reverse proxy accordingly).

## Repository layout

| Path | Purpose |
|------|---------|
| `campaignmind/backend/app/` | FastAPI app, routers, services |
| `campaignmind/backend/app/var/` | Local uploads and reel artifacts (gitignored) |
| `campaignmind/frontend/src/` | React UI |
| `CampaignMind_PRD.docx` | Product requirements document |

## License

Add a license file if you distribute this project publicly.
