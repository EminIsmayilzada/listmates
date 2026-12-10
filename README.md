# ListMates

ListMates is a website for notes and to-do lists, built around the idea of **socializing through
productivity**. You keep lists of tasks and notes, choose who sees each one, and your friends
comment, react and nudge you when you miss a daily task. Groups share lists, a daily word game and
Sudoku keep streaks going, and AI turns your month into a short productivity report.

**Live:** https://listmates-g7.austriaeast.cloudapp.azure.com

> **Signing in:** anyone with a Google account can sign in. Sign-in asks only for your name, email
> and picture, so there is no warning page.
>
> **Google Calendar** is optional: connect it in **Settings** so your tasks with a due date appear in
> your calendar and you can schedule group meetings. The Google app is published but not verified by
> Google, so for Calendar Google shows **"Google hasn't verified this app"**: click **Advanced**, then
> **Go to ListMates (unsafe)**, and tick the Calendar permission. An unverified app can have at most
> 100 users.
>
> [Privacy policy](https://listmates-g7.austriaeast.cloudapp.azure.com/privacy) ·
> [Terms of service](https://listmates-g7.austriaeast.cloudapp.azure.com/terms)

**Team:** Group 7 (Emin Ismayilzade, Suleyman Abiyev, Ali Garashli), CSCI 3509 Intro to Software
Engineering, Fall 2026.

## Features

The FR numbers come from our project proposal (see [docs/assignment2/API.md](docs/assignment2/API.md));
the `#` numbers are GitHub issues.

**Lists and editor**
- Create, edit, reorder (drag and drop) and delete lists and tasks (FR-02).
- Notes in a block editor (BlockNote) with text, checklists, links, images and PDFs; files are kept in GridFS, at most 10 MB (FR-03, #3).
- Due dates and daily tasks; a nightly job resets daily tasks and marks the missed ones (FR-04).
- Visibility per list: Personal, Network (accepted followers) or Public, at most 4 Public lists, checked on the server (FR-05).

**Social**
- Profiles with a bio and links, people search, and follow requests that need accepting (#6, #7).
- A friends feed of recently updated lists from the people you follow (#7).
- Comments (#8) and emoji reactions on lists and tasks (#9).
- Nudges: poke a friend about a daily task they missed, in the app and by email (#10).
- A notifications bell with an unread count (#11).

**Groups and assignments**
- Groups of a leader and some of their followers, with group lists every member can edit (#12).
- Assign group tasks to members, and see all your tasks in **My tasks** (#13).

**AI**
- **Break into steps:** AI splits a big task into smaller ones (#23). Its quality is measured in [docs/ai_evaluation.md](docs/ai_evaluation.md).
- All AI calls go to Groq, with Gemini as a backup. The AI only sees numbers and task titles, never note contents.

**Games**
- **Daily Word:** guess today's 5-letter word in 6 tries, with streaks (#17).
- A leaderboard with the people you follow, and reminders to friends who haven't played yet (#18, #19).
- **Daily Sudoku** (#21).

**Monthly report and email**
- On the 1st of each month, a report of your last month: the code computes the numbers from your activity, and AI writes a short summary (#22).
- Reports are emailed from the app's own sender account; you can turn emails off in Settings (#16).

**Google Calendar, Meet and Gmail**
- Connect Google Calendar in Settings (separately from sign-in, and you can disconnect it there); then tasks with a due date are synced to your calendar (#14).
- Any group member with Calendar connected can schedule a group meeting with a Google Meet link; Google emails every member an invitation (#15).
- Emails (nudges and monthly reports) are sent through Gmail from the app's own sender account (#16). Users are never asked for Gmail access.
- If Google stops accepting your Calendar connection, a banner asks you to reconnect it.

**Weather**
- A 4-day forecast for Baku on **My lists**, and the forecast next to tasks due in the next 16 days, from Open-Meteo (#20).

**Monitoring**
- The backend checks MongoDB, server errors, slow responses, AI failures, Google token refreshes and a business metric (no tasks completed in 24 hours) every minute and sends Telegram alerts (#24).
- Uptime Kuma checks `/health` from outside and alerts the same Telegram chat. See [docs/monitoring.md](docs/monitoring.md).

## Architecture

```mermaid
flowchart LR
    browser([Browser])

    subgraph azure["Azure VM (Ubuntu 24.04) running k3s"]
        traefik["Traefik Ingress<br/>TLS from cert-manager (Let's Encrypt)"]
        subgraph ns_app["namespace listmates"]
            frontend["frontend<br/>nginx serving the React app"]
            backend["backend<br/>FastAPI + APScheduler"]
        end
        subgraph ns_db["namespace mongodb"]
            mongo[("MongoDB 7.0 + GridFS<br/>MongoDB Kubernetes operator")]
        end
        subgraph ns_mon["namespace monitoring"]
            kuma["Uptime Kuma"]
        end
    end

    subgraph external["External services"]
        google["Google OAuth, Calendar,<br/>Meet, Gmail"]
        groq["Groq (Gemini as backup)"]
        meteo["Open-Meteo"]
        telegram["Telegram Bot API"]
    end

    subgraph github["GitHub"]
        actions["GitHub Actions<br/>tests, frontend build, images"]
        ghcr["ghcr.io images"]
    end

    browser -->|HTTPS| traefik
    traefik -->|"/"| frontend
    traefik -->|"/api, /health"| backend
    traefik --> kuma
    backend --> mongo
    backend --> google
    backend --> groq
    backend --> meteo
    backend -->|alerts| telegram
    kuma -->|"checks /health"| traefik
    kuma -->|alerts| telegram
    actions -->|pushes| ghcr
    ghcr -.->|pulled by k3s| ns_app
```

- The backend runs as one replica: its monitoring numbers, Calendar sync locks and token caches
  live in memory, and its scheduled jobs must run only once.
- Merging to `main` builds new images. `k8s/deploy.sh` on the VM installs or updates everything.
  See [k8s/README.md](k8s/README.md).

## Tech stack

| Part | Choice |
|---|---|
| Frontend | React + TypeScript (Vite), Tailwind CSS, shadcn/ui, TanStack Query, React Router, BlockNote editor, lucide icons |
| Backend | Python 3.12 (3.11+ works), FastAPI, Beanie, APScheduler, httpx2 |
| Database | MongoDB 7.0 + GridFS, through the MongoDB Controllers for Kubernetes operator; MongoDB Atlas or minikube for development |
| Sign-in | Google Sign-In (OAuth), with a JWT in an httpOnly cookie |
| AI | Groq API (OpenAI-compatible), Gemini as backup |
| Integrations | Google Calendar, Google Meet (through Calendar), Gmail, Open-Meteo weather |
| Monitoring | Uptime Kuma 2, backend rules with Telegram Bot API alerts, Python logging |
| Hosting | k3s on an Azure VM, Traefik Ingress, cert-manager with Let's Encrypt |
| CI/CD | GitHub Actions: backend tests and frontend build on every pull request; Docker images to ghcr.io on `main` |
| Tests | pytest with mongomock; Google, Groq, Telegram and Open-Meteo are mocked |

## Run it locally

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env               # then fill in the values (ask the team privately)
uvicorn app.main:app --reload
```

- API docs: http://127.0.0.1:8000/docs
- `backend/.env` needs at least `MONGODB_URI` and `MONGODB_DB`: a MongoDB Atlas database, or the
  local MongoDB on minikube from [k8s/README.md](k8s/README.md#local-mongodb-setup-minikube).
  Google sign-in also needs the `GOOGLE_*` values and `JWT_SECRET`. AI, Gmail and Telegram are
  optional: without their keys those features answer "not available" and the rest works.
- In development you can also call the API with the mock tokens `user-a-token`, `user-b-token`
  and `admin-token` (the **Authorize** button in `/docs`). They are turned off in production.

Outside production, an empty database is filled on startup with 3 mock users and 9 seed lists.
To reset your database to a full demo state, run from `backend/`:

```bash
python -m app.seed
```

**This deletes everything in the database named in `MONGODB_DB`**, then inserts the 3 mock users,
the 9 seed lists, an accepted follow (user-b follows user-a) and about two months of activity
events for user-a and user-b (data for the AI monthly report). To protect other databases, it only
runs when `MONGODB_DB` starts with `listmates`, and never when `APP_ENV` is `production`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 (use `localhost`, not `127.0.0.1`, or the login cookie won't reach the
app). With the backend running, Vite passes `/api` and `/health` calls on to it. More in
[frontend/README.md](frontend/README.md).

### Tests

```bash
cd backend && python -m pytest     # needs no internet: every external service is mocked
cd frontend && npm run build       # type-checks and builds the app
```

CI runs both on every pull request.

### More documentation

- [k8s/README.md](k8s/README.md): deploying to k3s on Azure, updates, rollback, troubleshooting, and the local MongoDB on minikube
- [docs/monitoring.md](docs/monitoring.md): the monitoring rules, the Telegram bot, Uptime Kuma, how to test each alert, and what to do when one arrives
- [docs/ai_evaluation.md](docs/ai_evaluation.md): how well the AI features work, measured with `backend/scripts/ai_eval.py` (valid-answer and fallback rates, response times)
- [docs/assignment2/](docs/assignment2/): the Assignment 2 API prototype docs and Postman collection, as submitted
- [frontend/README.md](frontend/README.md): frontend commands and conventions
- [CLAUDE.md](CLAUDE.md): the project's API, data and workflow rules

## Project structure

```
backend/     FastAPI REST API: routes, Beanie models, scheduler, integrations, and pytest tests
frontend/    React + TypeScript web app (Vite), served by nginx in production
k8s/         Kubernetes files and deploy.sh: app, MongoDB, cert-manager, Uptime Kuma
docs/        Documentation: monitoring and alert response, the AI evaluation, and the Assignment 2 API prototype (do not edit)
.github/     GitHub Actions: CI (tests, build) and image publishing to ghcr.io
CLAUDE.md    Project rules for the team and Claude Code
```

## Team and contributions

| Member | Areas of work |
|---|---|
| **Emin Ismayilzade** | Project setup (rules, CI, the Assignment 2 API prototype and its docs); AI: Break into steps and the monthly report (statistics, AI summary, report page); the daily games (Daily Word with streaks, Sudoku, leaderboard and reminders); Google Calendar sync, Meet meetings and Gmail emails; monitoring with Telegram alerts; Docker images and the k3s deployment on Azure; weather |
| **Suleyman Abiyev** | The database: MongoDB with Beanie, data models and the scheduler; the lists backend (storage, reordering, server-side visibility, nightly reset of daily tasks, activity events, seed data); MongoDB on Kubernetes with the operator; the social backend (profiles, follow requests, feed, notifications, comments, reactions, image and PDF uploads); groups, nudges, task assignments and My tasks |
| **Ali Garashli** | The frontend: app setup (Vite, Tailwind, shadcn/ui, layout, routing, API client); Google sign-in and cookie sessions; the login, My lists and list pages with the BlockNote editor, uploads, due dates and visibility; the social screens (profiles, settings, people search, follow requests, feed, comments, reactions, nudges, notifications, groups, My tasks) |

## How we work

- Every feature is a GitHub issue (FR-01 to FR-24 from the proposal) on the project board, with an owner and a week.
- One issue = one branch = one pull request. A teammate approves, and the author merges with **Create a merge commit**.
- CI runs the backend tests and the frontend build on every pull request.
- Secrets live in `.env` files only, never in Git.
- [CLAUDE.md](CLAUDE.md) has the coding rules all of us (and Claude Code) follow.
