# The Sikkim Daily

Lightweight **reader-facing mobile news app** + **Render-ready AI/scraping backend**, designed for ~10,000 everyday readers in Sikkim with near-zero server cost.

All poster/card rendering happens **on the user's phone** only when they tap **Share Card** or **Save PNG** — the backend sends tiny gzipped JSON payloads only.

## Repository Layout

| Folder | What it is |
|---|---|
| `server/` | Lightweight Python stdlib backend for **Render Free** (`httpx`, `feedparser`, `beautifulsoup4`, `PyYAML` only — no OpenCV, FFmpeg, `yt-dlp`, `gallery-dl`, Pillow, or `pypdf`) |
| `app/` | Non-dev **Expo / React Native + TypeScript** reader app (`Today · Saved · Settings`) using The Sikkim Daily branding, bundled offline SVG fallback art, framed `fb_embed` cards, and on-device `4:5` / `9:16` PNG sharing |
| `.github/workflows/` | Automated tests (`ci.yml`) and cloud Android APK builds (`build-apk.yml`) |

## Backend (`server/`) — Render Free Deployment

1. Create a **New Blueprint** (or Web Service) on Render connected to this repository — it automatically reads `render.yaml` at the repo root (with `rootDir: server`).
2. Set `ADMIN_PASSWORD` (8+ chars; generated automatically by `render.yaml`).
3. Optional environment variables (all safe to leave blank at first):
   - **AI pipeline** (`Groq → Gemini → OpenRouter → NVIDIA`, pure HTTP with hallucination guardrails & rule-based fallback): `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `NVIDIA_API_KEY`
   - **Auto-publish**: `DEFAULT_AUTO_PUBLISH=false` *(default: drafts wait for review in `/admin`)*
   - **Telegram DB backup** *(keeps SQLite safe across Render Free restarts)*: `TELEGRAM_BACKUP_ENABLED=true`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
   - **Meta Graph public reads** *(stores permalinks as `fb_embed`, never expiring `fbcdn.net` image URLs)*: `META_RADAR_TOKEN`, `META_IG_USER_ID`
4. Open `https://<your-service>.onrender.com/admin` from your phone to approve drafts, publish manual Breaking/Road updates, set the top breaking banner, inspect source/AI health, and trigger **Scrape now**.

### Endpoints

- `GET /health` · `GET /version` — open health & version checks
- `GET /api/meta.json` — tiny payload (`version`, `updated_at`, `breaking_banner`, `min_app_version`, `published_count`) with `ETag`
- `GET /api/feed.json` — pre-gzipped in-memory cached JSON feed (`ETag` / `304 Not Modified`, optional `?category=`, `?district=`, `?limit=`)
- `GET /api/stories/<id>` — single published story JSON
- `GET /admin` & `/api/admin/*` — password-protected mobile admin panel

### Run Server Locally

```bash
cd server
pip install -r requirements-dev.txt
pytest -v
ADMIN_PASSWORD=dev-secret-pass python start.py
```

## Reader App (`app/`) — Phone-Only Workflow

- **Fastest phone preview:** Open `app/` in Expo / StackBlitz / EAS or run `npx expo start` and open in **Expo Go**.
- **Point to your Render server:** In the app's **Settings → Feed Server Address**, paste your Render URL and tap **Save & Refresh Feed** (also set default in `app/app.json` → `expo.extra.apiBaseUrl`).
- **Build Android APK without a PC:** Go to **Actions → Build Android APK → Run workflow** on GitHub and download `sikkim-daily-reader-apk`.

## Brand Assets & Licensing

- Real transparent logo (`logo-clear.png`), app icon (`logo.png`), and `FiraSansCondensed` fonts (`OFL.txt`) reused from `The Sikkim Daily`.
- Offline category fallback scenes are bundled as pure vector SVGs (`app/src/components/FallbackArt.tsx`).
