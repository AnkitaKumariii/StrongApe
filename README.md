# StrongApe: Gamified Fitness Social Network

**Live site:** [https://strong-ape-sfcd.vercel.app/](https://strong-ape-sfcd.vercel.app/)

StrongApe is a gamified fitness social network. You check in your workouts to earn XP, level up and keep a streak going, share posts with other lifters, find people who train at your gym, join communities and challenges, scan your food for nutrition, and chat with an AI Coach that knows your training data.

It is a React + TypeScript frontend (on Vercel) talking to a FastAPI backend (on Render) with a PostgreSQL database (on Supabase).

---

## 🚀 Features

### 🎮 Progress and gamification
* **Workout check-ins**: one check-in a day earns 200 XP.
* **Levels**: every 1,000 XP is a new level.
* **Streaks**: checking in on consecutive days grows your streak; missing a day starts it again at 1.
* **Leaderboard**: ranks everyone by XP, level and streak.

### 🤖 AI Coach
* **Coach chat** (`/coach`): ask about your training, food or progress. The coach reads your check-ins, food scans and workout plan to answer.
* **Confirm before change**: when the coach suggests a change (for example a new workout plan), it shows the suggestion as a card, and nothing is saved until you tap **Confirm**.
* **Coach on the homepage**: a small ape face that reacts to your streak. Drag it anywhere (double-click resets its spot) and open it for the same chat.

### 👥 Social
* **Feed**: post updates with photos, like and comment on posts, and open any post on its own page.
* **Notifications**: a bell that tells you about likes, comments and finished challenges.
* **Direct messages**: real-time chat over WebSockets, with online status and read/unread tracking. Deleting a chat removes it only for you.
* **Nearby Apes**: pick the gym you train at (or add it) and see who else trains there. Your own location is never stored; it is only used once to sort gyms by distance. A privacy setting hides you from gym member lists.

### 🏆 Communities and challenges
* **Communities**: join fitness groups or create your own.
* **Challenges**: join multi-day challenges, log progress each day, and earn the challenge's XP reward when you finish.

### 🥗 Nutrition and routines
* **Food Scanner**: upload a photo of a meal and Gemini estimates calories, protein, carbs and fat. Scans are saved to your history.
* **Workout Routines**: generate a workout plan with Gemini from your fitness profile. Your newest plan is your current plan.

### 🔐 Accounts
* Sign up with email and password, or sign in with Google.

---

## 🛠 Tech stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, Vite 8, TypeScript, Tailwind CSS 4, Framer Motion, GSAP, React Router 7, Radix UI, Lucide and Tabler icons |
| **Backend** | FastAPI (Python 3), Uvicorn, WebSockets for chat |
| **Database** | SQLAlchemy 2.0 (async), Alembic migrations. PostgreSQL (`asyncpg`) in production, SQLite (`aiosqlite`) for local work and tests |
| **Auth** | JWT bearer tokens, bcrypt password hashing, Google Sign-In |
| **AI** | Google Gemini through the `google-genai` SDK (food scanner, workout plans, AI Coach) |
| **Optional** | Redis for sharing online status and rate limits between backend instances |
| **Testing** | Pytest with `pytest-asyncio` |
| **Hosting** | Vercel (frontend), Render (backend), Supabase (PostgreSQL) |

---

## 📂 Project structure

```text
StrongApe/
├── backend/                    # FastAPI app
│   ├── app/
│   │   ├── routes/             # API endpoints (auth, posts, chats, coach, gyms, ...)
│   │   ├── controllers/        # Request handling for the larger features
│   │   ├── services/           # Business logic (XP, check-ins, Gemini, coach, gyms, demo data)
│   │   ├── models/             # SQLAlchemy models
│   │   ├── schemas/            # Pydantic request/response schemas
│   │   ├── core/               # Config, database, security, rate limits, uploads
│   │   ├── tests/              # Pytest suite
│   │   └── main.py             # FastAPI entry point
│   ├── migrations/             # Alembic migrations
│   ├── scripts/                # Demo data script
│   ├── .env.example            # Every backend setting, with notes
│   └── requirements.txt
├── src/                        # React frontend
│   ├── components/
│   │   ├── domain/             # Feature components (posts, XP, streaks, coach/)
│   │   ├── layout/             # Sidebar, mobile nav, auth forms, notifications bell
│   │   └── ui/                 # Reusable UI pieces
│   ├── context/                # AuthContext
│   ├── lib/                    # API client, chat hook, theme, helpers
│   ├── pages/                  # One file per page
│   ├── App.tsx                 # Routes
│   └── main.tsx
├── .github/workflows/          # Keep-backend-awake ping
├── docker-compose.yml          # Local PostgreSQL and Redis (optional)
├── render.yaml                 # Render backend blueprint
├── vercel.json                 # Vercel config and Content Security Policy
└── package.json
```

---

## ⚙️ Running it locally

You need [Node.js](https://nodejs.org/) 20 or newer, [Python](https://www.python.org/) 3.10 or newer, and Git. Docker is optional.

### 1. Backend

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
cd backend
uvicorn app.main:app --reload
```

The defaults in `.env.example` work as they are: SQLite, development mode, and a random JWT secret (so you're signed out whenever the server restarts). The API runs at `http://127.0.0.1:8000`, with interactive docs at `/docs`.

Settings worth knowing in `backend/.env`:

| Setting | What it does |
| :--- | :--- |
| `GEMINI_API_KEY` | Needed for the Food Scanner, Workout Routines and AI Coach. Get one at [Google AI Studio](https://aistudio.google.com/apikey). |
| `GOOGLE_CLIENT_ID` | Needed for Google sign-in. |
| `DATABASE_URL` | SQLite by default. For PostgreSQL, run `docker compose up -d db` and use `postgresql+asyncpg://postgres:postgres@localhost:5432/strongape`. |
| `REDIS_URL` | Optional. Without it, online status and rate limits are kept in memory, which is fine for one server. `docker compose up -d redis` starts one. |
| `SEED_DEMO_DATA` | Adds example gyms, athletes, communities, challenges and posts so a fresh site isn't empty. Remove them with `python -m scripts.demo_data remove` from `backend/`. |
| `ENVIRONMENT` | Anything other than `development` is production, which refuses to start without a strong `JWT_SECRET_KEY`, explicit `CORS_ORIGINS` and a `DATABASE_URL`. |

### 2. Frontend

In a second terminal, from the project root:

```bash
npm install
npm run dev
```

Open `http://localhost:5173`. Use `localhost`, not `127.0.0.1`, because that is the origin the backend allows by default. Vite forwards `/api`, `/static` and `/ws` to the backend on port 8000, so no frontend `.env` is needed locally. In production, `VITE_API_URL` points the frontend at the backend.

### Database migrations

The schema is managed with [Alembic](https://alembic.sqlalchemy.org/) in `backend/migrations/`. The server runs `alembic upgrade head` every time it starts, so a deploy updates the database by itself, and databases from before migrations are upgraded without losing data.

When you change a model, add a migration and commit it:

```bash
cd backend
alembic revision --autogenerate -m "describe the change"
# review the new file in migrations/versions/, then
alembic upgrade head
```

---

## 🧪 Tests

The backend tests use their own in-memory SQLite database and a scripted stand-in for Gemini, so they need no keys or services:

```bash
cd backend
pip install -r requirements-dev.txt   # test tools, not needed on the server
pytest -v
```

For the frontend, `npm run lint` and `npm run build` (which also type-checks).

---

## ☁️ Deployment

* **Backend (Render)**: `render.yaml` describes the `strongape-1` web service. Its root folder is `backend`, and its settings come from the `strongape` environment group. Changing a value in the group doesn't redeploy by itself; use **Manual Deploy > Deploy latest commit**.
* **Database (Supabase)**: PostgreSQL, reached through the Supabase session pooler. Set it as `DATABASE_URL` in the Render environment group.
* **Frontend (Vercel)**: builds with `npm run build`. `vercel.json` sends a strict Content Security Policy whose `connect-src` names the backend (`https://strongape-1.onrender.com` and the matching `wss://` address for chat). If the backend moves, update both, or the site can't reach it. Google sign-in hosts are already allowed.
* **Keep-awake ping**: Render's free plan sleeps after 15 idle minutes. `.github/workflows/keep-backend-awake.yml` pings the health check every 10 minutes so the first visitor doesn't get "Failed to fetch". The frontend also retries reads while the backend wakes up.

---

## ✨ Design
* **Light and dark mode**, switchable from the sidebar.
* **Animations** with Framer Motion and GSAP.
* **Responsive layout**: a collapsible sidebar on desktop and a bottom navigation bar on phones.
