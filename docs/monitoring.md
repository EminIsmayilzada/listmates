# Monitoring and Telegram alerts

ListMates is watched in two ways, and both send their alerts to the same Telegram chat:

| Who watches | What it sees | Where |
|---|---|---|
| **Uptime Kuma** (outside the backend) | Is the API up at all? It calls `GET /health` every 60 s. | Its own web UI |
| **The backend itself** | MongoDB, server errors, slow responses, AI failures, Google token refreshes | `backend/app/monitoring.py` |

Uptime Kuma still works when the backend is down, which the backend cannot report itself.
The backend's own rules catch problems Uptime Kuma cannot see, for example an AI provider that fails
while `/health` is fine.

## What the backend checks

Every request is recorded by a middleware (`RequestMetricsMiddleware` in `backend/app/metrics.py`):
its status code and how long it took, up to the last byte of the response. The background work that
runs after it (calendar sync, emails) is not counted. The AI and Google code record their own events
(`ai_success`, `ai_failure`, `ai_unusable`, `google_refresh_failed`).

A scheduler job (`backend/app/scheduler.py`) runs the rules once a minute. It does not run in the
tests (`APP_ENV=test`).

| Rule | Alerts when | Window |
|---|---|---|
| `mongodb` | The MongoDB ping (`ping_db()`, 5 s timeout) fails **2 checks in a row** | 2 checks, about 1 minute apart |
| `server_errors` | **More than 10** responses with status 5xx (500, 503, ...) | last 5 minutes |
| `slow_responses` | The average response time is **over 3 s**, with **at least 20** requests | last 5 minutes |
| `ai_failures` | **More than 10%** of AI calls failed, with **at least 10** calls | last 1 hour |
| `google_refresh` | **3 or more** Google token refreshes failed | last 10 minutes |

Notes on the rules:

- `server_errors` counts errors and ignores the number of requests. 4xx answers (bad input, not
  signed in, not found) are the client's problem, so they are not counted.
- `ai_failures`: failure rate = failed calls / all calls. An AI answer that came back but could not
  be used (wrong JSON shape) records `ai_success`, `ai_failure` and `ai_unusable`. The rule counts it
  once, as one failed call: calls = `ai_success` + `ai_failure` - `ai_unusable`.
- `google_refresh`: a user who revoked access (`invalid_grant`) is the user's own state, not our
  failure, so it is not counted. Those users see the Reconnect banner (Google Calendar) instead.

### When messages are sent

- **`[ALERT] ...`**: when a rule is bad. A rule alerts **at most once per 15 minutes**. If it is
  still bad 15 minutes later, the alert is sent again as a reminder.
- **`[RECOVERED] ...`**: at the first check where the rule is fine again, and only after an alert.
- If a rule recovers and breaks again within 15 minutes of its last alert, the new alert waits until
  those 15 minutes have passed.

Every message names the rule, the numbers the rule saw, the time in Baku and `APP_ENV`:

```
[ALERT] MongoDB is unreachable
Rule: mongodb
Failed pings in a row: 2 (alert at 2). Last error: ServerSelectionTimeoutError.
Time: 2026-12-05 14:03:09 (Baku)
Environment: production
```

```
[RECOVERED] MongoDB is reachable again
Rule: mongodb
The database answered the ping.
Time: 2026-12-05 14:05:09 (Baku)
Environment: production
```

Messages are also written to the backend log, `[ALERT]` lines as warnings. Without Telegram
settings the backend only logs them.

### Limits

- The numbers are kept in memory, in one backend process. A restart starts from zero, and request
  durations are kept for 1 hour.
- With more than one backend replica, each one checks only its own requests. Each one also pings
  MongoDB, so a MongoDB outage is reported once per replica.

## Set up the Telegram bot

You need a bot token (`TELEGRAM_BOT_TOKEN`) and the id of the chat it writes to (`TELEGRAM_CHAT_ID`).

1. **Create the bot.** In Telegram, open **@BotFather** and send `/newbot`. Give it a name
   (e.g. `ListMates Alerts`) and a username that ends in `bot` (e.g. `listmates_alerts_bot`).
   BotFather replies with the token, which looks like `123456789:AA...`.
   **The token is a secret.** Anyone who has it can control the bot.
2. **Pick the chat.**
   - *Team group (recommended):* create a group with the team, add the bot to it, then send
     `/start@<your_bot_username>` in the group so the bot sees a message.
   - *Only you:* open the bot's chat and press **Start**.
3. **Find the chat id.** Open this address in your browser, with your token in place of `<TOKEN>`:
   `https://api.telegram.org/bot<TOKEN>/getUpdates`
   Look for `"chat":{"id":...}` in the answer. A group id is negative, e.g. `-1001234567890`;
   a private chat id is positive. If the result list is empty, send the bot another message and
   reload. Do not paste this address anywhere, because it contains the token.
4. **Put both in `backend/.env`** (never in git):
   ```
   TELEGRAM_BOT_TOKEN=123456789:AA...
   TELEGRAM_CHAT_ID=-1001234567890
   ```
   In Kubernetes they go in the backend's Secret, like the other keys.
5. **Check it** (from `backend/`):
   ```
   python -m app.monitoring test
   ```
   The chat should get `[TEST] ListMates monitoring works`, with the time and `APP_ENV`.

The backend never logs the token. Its own errors are logged by type and status only, and httpx2's
request log lines for Telegram are dropped, because the URL contains the token.

## Set up Uptime Kuma

Uptime Kuma checks `/health` from outside. `/health` answers **200** when the API is up and
MongoDB answers its ping, and **503** when MongoDB does not.

1. **Run it.** On your machine with Docker:
   ```
   docker run -d --restart=always -p 3001:3001 -v uptime-kuma:/app/data --name uptime-kuma louislam/uptime-kuma:2-slim
   ```
   Then open http://localhost:3001. If it asks which database to use, choose **SQLite** (the
   `2-slim` image has no embedded MariaDB). Then create the admin account. On the server it runs from
   `k8s/monitoring/uptime-kuma.yaml` at https://74.148.50.37.nip.io (`k8s/deploy.sh`, `k8s/README.md`).
2. **Add the Telegram notification.** Go to **Settings -> Notifications -> Setup Notification**
   and choose **Notification Type: Telegram**. Paste the same **Bot Token** and **Chat ID** as above
   and press **Test**; a test message should arrive. Tick **Default enabled** and press **Save**.
3. **Add the monitor.** Press **Add New Monitor**:
   - **Monitor Type:** HTTP(s)
   - **Friendly Name:** ListMates API
   - **URL:** the backend's `/health`:
     - Uptime Kuma in Docker, backend on your machine: `http://host.docker.internal:8000/health`
     - On the server (recommended): the public URL, `https://listmates-g7.austriaeast.cloudapp.azure.com/health`.
       It checks the whole path: DNS, TLS, Traefik and the backend.
     - Only inside the cluster: `http://backend.listmates.svc.cluster.local:8000/health`
   - **Heartbeat Interval:** 60 seconds
   - **Retries:** 1, so one slow answer does not page anyone
   - **Accepted Status Codes:** 200-299. A 503 from `/health` counts as down.
   - **Notifications:** the Telegram notification is ticked
   - Press **Save**.
4. **Check it.** Stop the backend. After the retry, about 2 minutes, Telegram gets a "Down" message
   from Uptime Kuma. Start the backend again and an "Up" message follows.

## How to test each alert

### Quick check: `simulate`

The commands below use the real `backend/.env` and send real Telegram messages. Run them from
`backend/`. They never run in the tests.

```
python -m app.monitoring --help             # lists the commands and the rule names
python -m app.monitoring test               # one [TEST] message
python -m app.monitoring simulate <rule>    # the rule's real [ALERT], then its [RECOVERED]
```

`simulate` feeds made-up numbers through the real rule code on a fake clock, so the messages have
the exact text a real alert would have. It runs in its own process and does not touch the running
server. The rule names are:

| `simulate` rule | Made-up numbers for the alert | Then, for the recovery |
|---|---|---|
| `mongodb` | 2 failed pings in a row (`Last error: SimulatedOutage`) | the ping answers |
| `server_errors` | 12 responses with status 500 | 5 minutes later, 30 good responses |
| `slow_responses` | 25 requests of 4.2 s | 5 minutes later, 25 requests of 0.2 s |
| `ai_failures` | 13 calls, 4 failed, 1 of them an unusable answer (30.8%) | 1 hour later, 12 good calls |
| `google_refresh` | 3 failed token refreshes | 10 minutes later, none |

The command exits with code 0 if Telegram accepted every message, and prints each message it sent.

### For real, against a running backend

| Rule | How to cause it | What you should see |
|---|---|---|
| `mongodb` | Stop MongoDB while the backend runs: stop the local `mongod`, scale the MongoDB pods to 0, or remove your IP from Atlas *Network Access*. | `[ALERT] MongoDB is unreachable` after about 2 minutes, `[RECOVERED]` a minute after MongoDB is back. Uptime Kuma also reports down, because `/health` answers 503. |
| `server_errors` | While MongoDB is down, call `/health` more than 10 times within 5 minutes. Each call answers 503. | `[ALERT] Too many server errors` at the next check. |
| `slow_responses` | Hard to cause safely. Use `simulate slow_responses`. | |
| `ai_failures` | Set `GROQ_API_KEY` to a wrong value, restart, and use *Break into steps* 10 times within an hour. | `[ALERT] AI calls are failing` (100% of 10 calls). Fix the key; it recovers once the failures are an hour old. |
| `google_refresh` | Set `GOOGLE_CLIENT_SECRET` to a wrong value, restart, and change dated tasks for a Google-connected user 3 times within 10 minutes (each change syncs to Calendar). | `[ALERT] Google token refresh is failing`. It recovers 10 minutes after the last failure. |
| Uptime Kuma | Stop the backend. | Uptime Kuma's "Down" message, then "Up" when it is back. |

Put every value you changed back afterwards, and restart the backend.

## Where it is in the code

- `backend/app/metrics.py`: in-memory counters and the request middleware
- `backend/app/monitoring.py`: the rules, cooldown and recovery, and the `test` and `simulate` commands
- `backend/app/telegram.py`: `send_message(text)`, which skips when the settings are missing
- `backend/app/scheduler.py`: the job that runs every minute
- `backend/tests/test_monitoring.py`: tests with a fake clock and a fake Telegram
