# Running StrongApe Locally

To run the StrongApe application locally, you need to start three things:
1. **Redis** (Database for real-time chat presence)
2. **Backend** (FastAPI Python server)
3. **Frontend** (Vite React app)

Here is the exact step-by-step process.

---

## 1. Start Redis (via Docker)

The chat system requires a running Redis instance to track who is currently online.

1. **Open the "Docker" app** on your Mac (from the Applications folder).
2. Wait for it to start. You will see a small whale icon in your top menu bar. Once it stops animating and says "Docker Desktop is running", you're ready.
3. Open a **new terminal window** and run:

```bash
cd /Users/shubhamkumar/Desktop/StrongApe
docker compose up -d redis
```

*(You only need to run this command once. Redis will stay running in the background until you manually stop it or restart your computer.)*

---

## 2. Start the Backend (FastAPI)

In a new terminal window, activate the Python virtual environment and start the server:

```bash
cd /Users/shubhamkumar/Desktop/StrongApe/backend
source ../venv/bin/activate
uvicorn app.main:app --reload
```

The backend API will be available at: `http://localhost:8000`

---

## 3. Start the Frontend (Vite)

In another new terminal window, start the React frontend:

```bash
cd /Users/shubhamkumar/Desktop/StrongApe
npm run dev
```

The frontend app will be available at: `http://localhost:5173`

---

## Troubleshooting

- **"zsh: command not found: docker"**: You forgot to open the Docker Desktop app, or you are using an old terminal window that hasn't recognized Docker yet. Open a brand new terminal window after Docker finishes starting.
- **"ModuleNotFoundError: No module named 'redis'"**: Make sure you activated the virtual environment (`source ../venv/bin/activate`) before starting the backend.
