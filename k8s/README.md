# Kubernetes

Files for running ListMates on Kubernetes: k3s on the Azure VM in production, and minikube on a
laptop for a local MongoDB.

| Path | What it is |
|---|---|
| `deploy.sh` | Deploys everything on the k3s server. Safe to run again; use it for updates too. |
| `app/` | Namespace `listmates`: backend and frontend (Deployments and Services) and one Ingress |
| `monitoring/uptime-kuma.yaml` | Namespace `monitoring`: Uptime Kuma 2 (`louislam/uptime-kuma:2-slim`, SQLite) with a 1Gi volume, a Service and an Ingress |
| `cert-manager/cluster-issuer.yaml` | The Let's Encrypt ClusterIssuer `letsencrypt-prod` (HTTP-01 through Traefik) |
| `mongodb/` | MongoDB Community 7.0 through the official MongoDB Controllers for Kubernetes operator (not the Bitnami chart) |
| `setup.sh`, `setup.ps1` | Local only: MongoDB on minikube (see the end of this file) |

## Production on Azure (k3s)

```
            https://listmates-g7.austriaeast.cloudapp.azure.com
                                   |
                       Traefik (k3s) + cert-manager TLS
              /api, /health  |                 |  everything else
                             v                 v
              backend:8000 (FastAPI)     frontend:80 (nginx)        namespace listmates
                             |
                             v
           listmates-db (MongoDB 7.0 replica set, 1 member)          namespace mongodb

           https://74.148.50.37.nip.io -> uptime-kuma:3001           namespace monitoring
```

The server is an Ubuntu 24.04 VM on Azure (2 vCPU, 8 GiB) with k3s (Traefik included) and helm 3:

- Host: `listmates-g7.austriaeast.cloudapp.azure.com`
- IP: `74.148.50.37`
- Ports 80 and 443 are open in the VM's network security group

MongoDB is version **7.0**, not 8.0. MongoDB 8.0 and newer cannot start on Linux kernel 6.19 or
newer ("Linux kernel versions 6.19 and newer has a known incompatibility with this version of
MongoDB", SERVER-121912), and this VM runs a newer kernel. 7.0 is not affected. Check the kernel
with `uname -r` before you move to a newer MongoDB.

The backend runs as **one replica** on purpose. Its monitoring metrics, alert state, Calendar sync
locks and Google token caches live in memory, and its scheduler (nightly reset, monthly reports)
must run only once. An update stops the old pod before it starts the new one, so expect a few
seconds of downtime.

### 1. Before the first deploy

1. **The images are on ghcr.io and public.**
   - Merging to `main` runs `.github/workflows/images.yml`. It pushes
     `ghcr.io/eminismayilzada/listmates-backend` and `ghcr.io/eminismayilzada/listmates-frontend`.
   - After that first push, make both packages public: on GitHub open your profile -> **Packages** ->
     the package -> **Package settings** -> **Change visibility** -> **Public**. Then the cluster can
     pull them without an image pull secret.
2. **Google Cloud knows the production address.** Open **Google Auth Platform -> Clients -> our
   client** and add this to **Authorized redirect URIs**:
   `https://listmates-g7.austriaeast.cloudapp.azure.com/api/v1/auth/google/callback`
   The app is **published** (Google Auth Platform -> **Audience** -> *In production*) but not
   verified by Google. See [The Google app is published](#the-google-app-is-published-not-verified).
3. **The DNS name points at the VM.** In the Azure portal, open the VM's public IP ->
   **Configuration** -> **DNS name label** (`listmates-g7`). `nslookup listmates-g7.austriaeast.cloudapp.azure.com`
   must give `74.148.50.37`. Let's Encrypt checks the name over port 80, so port 80 must stay open.

### 2. Prepare the VM (once)

```bash
ssh azureuser@74.148.50.37

# kubectl and helm as your own user (k3s keeps its kubeconfig readable by root only)
mkdir -p ~/.kube
sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
sudo chown "$(id -u):$(id -g)" ~/.kube/config
chmod 600 ~/.kube/config
kubectl get nodes                              # one node, Ready
kubectl get pods -n kube-system | grep traefik # Traefik is running

# envsubst (used by deploy.sh) and git
sudo apt-get update && sudo apt-get install -y gettext-base git

git clone https://github.com/EminIsmayilzada/listmates.git
cd listmates
```

### 3. The backend's settings: `backend/.env.production`

```bash
cp backend/.env.production.example backend/.env.production
chmod 600 backend/.env.production
nano backend/.env.production
```

- Fill in the secrets: Google client ID and secret, a **new** `JWT_SECRET`, the AI key, and the
  Gmail and Telegram values. To make a JWT secret:
  `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`
- `GMAIL_SENDER_REFRESH_TOKEN` must come from `scripts/gmail_authorize.py` run **after** the app
  was published. A token made in Testing mode stops working after 7 days. See
  [The Google app is published](#the-google-app-is-published-not-verified).
- Leave `MONGODB_URI` empty. `deploy.sh` fills in the in-cluster MongoDB with the password from
  the Secret `listmates-db-password`, so the password exists in one place only:
  `mongodb://listmates:<password>@listmates-db-0.listmates-db-svc.mongodb.svc.cluster.local:27017/listmates?authSource=admin&replicaSet=listmates-db`.
  Inside the cluster the driver can reach the replica set member by its name, so it uses
  `replicaSet=listmates-db`, not the `directConnection=true` needed with a port-forward.
- Write `KEY=value` with no quotes and no comment after the value. kubectl keeps everything after
  `=`, and `deploy.sh` refuses lines that would go wrong.
- `APP_ENV=production`, `MONGODB_DB=listmates`, `FRONTEND_URL` and `GOOGLE_REDIRECT_URI` are set
  in `k8s/app/backend.yaml` from the host name, and they win over this file. `APP_ENV` is in both
  places, so a missing line can never start production as a development server. A development
  server would put the mock users and seed lists in the database and accept the mock tokens.

The file never goes into git (`.gitignore`) or into an image (`.dockerignore`).

### 4. Deploy

```bash
ACME_EMAIL=you@example.com bash k8s/deploy.sh
```

`ACME_EMAIL` is the Let's Encrypt account email; certificate expiry warnings go there. It is needed
on the first run only. The host names have defaults, so on another server set them as well:
`APP_HOST=... KUMA_HOST=... ACME_EMAIL=... bash k8s/deploy.sh`.

What it does:

1. Checks that `kubectl`, `helm` and `envsubst` exist and that the cluster answers.
2. Checks `backend/.env.production`: its format, and that `JWT_SECRET` and the Google client ID and
   secret are filled in.
3. Installs **cert-manager** (Helm, namespace `cert-manager`) if missing, and creates or updates
   the **ClusterIssuer** `letsencrypt-prod`.
4. Installs the **MongoDB operator** (Helm, namespace `mongodb`) if missing.
5. Creates the MongoDB password Secret if missing. It uses `LISTMATES_DB_PASSWORD`, asks for one,
   or generates one when you press Enter. Then it applies `mongodb/replicaset.yaml` and waits until
   MongoDB runs.
6. Creates or updates the Secret **`listmates-backend`** from `backend/.env.production`, with the
   MongoDB URI filled in.
7. Applies `app/` and `monitoring/` with `envsubst` (`APP_HOST`, `KUMA_HOST`). It restarts the
   backend and frontend so they pull the newest `latest` images and read the Secret again.
8. Waits for the three rollouts and the two certificates, then prints the URLs.

The first run takes about 5 to 10 minutes, mostly downloading images.

### 5. Check it

```bash
curl https://listmates-g7.austriaeast.cloudapp.azure.com/health   # {"success":true,...,"db":"ok"}
kubectl get pods -n listmates
kubectl get pods -n monitoring
kubectl get pods -n mongodb
kubectl get certificate -A                                         # READY True
```

Then open https://listmates-g7.austriaeast.cloudapp.azure.com and sign in with Google.
`http://` redirects to `https://`. The login cookie is Secure in production, so it only works over
HTTPS. The database starts empty: there are no demo users in production.

### 6. Uptime Kuma

Open https://74.148.50.37.nip.io and create the admin account straight away. Until you do, anyone
who opens the page can create it. If it first asks which database to use, choose **SQLite**: the
`2-slim` image has no embedded MariaDB, and the SQLite file lives on the 1Gi volume. Then follow [docs/monitoring.md](../docs/monitoring.md#set-up-uptime-kuma):

- Add the Telegram notification.
- Add an HTTP(s) monitor on `https://listmates-g7.austriaeast.cloudapp.azure.com/health` every 60 s.
  The public URL checks the whole path: DNS, TLS, Traefik and the backend.

`nip.io` turns `74.148.50.37.nip.io` into `74.148.50.37` without any DNS setup. Many people get
certificates for nip.io names. If Let's Encrypt refuses with a rate-limit error, use
`KUMA_HOST=74-148-50-37.sslip.io` (the same idea, another domain) and run `deploy.sh` again.

### The Google app is published (not verified)

The Google app (Google Auth Platform -> **Audience**) is **In production** but not verified by Google:

- Anyone with a Google account can sign in, with no warning page: sign-in asks only for the
  basic scopes (`openid email profile`).
- Google Calendar (`calendar.events`, a sensitive scope) is asked for only when a user clicks
  **Connect Google Calendar** in Settings. That is when Google shows "Google hasn't verified this
  app": click **Advanced**, then **Go to ListMates (unsafe)**, and tick the Calendar permission. The
  connect uses the same redirect URI as sign-in (`/api/v1/auth/google/callback`), so nothing new
  is needed in Google Cloud.
- An unverified app can have at most 100 users. Verification would remove the warning and the
  limit, but it needs a review by Google, which we have not asked for.

**Why we published it.** In *Testing* mode Google lets only the listed test users sign in, and
their refresh tokens expire after **7 days**. Every week each user's Calendar sync stopped (they
got the Reconnect banner), and so did all email, because the Gmail sender's token expired too.
Refresh tokens made after publishing don't have that limit.

**After publishing, make the Gmail sender token again.** A token made in Testing mode still
expires 7 days after it was made. Make a new one:

1. On your own computer (the script needs a browser), in `backend/`. `backend/.env` must have the
   same `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` as production: a refresh token only works with
   the client that made it. `http://localhost:8765/` must be in the client's **Authorized
   redirect URIs**.
   ```bash
   python scripts/gmail_authorize.py
   ```
2. Sign in with the **sender** account and allow sending email (go past the "hasn't verified"
   screen as above). The script prints `GMAIL_SENDER_REFRESH_TOKEN`.
3. On the VM, put it into `backend/.env.production`, together with `GMAIL_SENDER_EMAIL`, with
   `nano`. Never paste the token into chat, an issue or a commit.
4. Run `bash k8s/deploy.sh`. It updates the Secret and restarts the backend.
5. Check it: on the Report page, email a report to yourself.

Users who signed in while the app was in Testing mode have the same 7-day Calendar tokens. When
theirs expires they see the Reconnect banner, which runs Connect Google Calendar once more. Their
new token lasts. Signing in never changes or removes a stored Calendar token.

### Updates

- **New code:** merge the pull request. The workflow pushes new `latest` images in a few minutes.
  Then, on the VM:
  ```bash
  cd ~/listmates && git pull && bash k8s/deploy.sh
  ```
- **Changed settings:** edit `backend/.env.production` and run `bash k8s/deploy.sh` again. A key
  you remove from the file is removed from the Secret too.
- **Roll back:** run `kubectl set image -n listmates deployment/backend backend=ghcr.io/eminismayilzada/listmates-backend:<short sha>`
  with the sha of a good commit (the images are tagged with it too). The next `deploy.sh` goes
  back to `latest`.

### When something goes wrong

| What you see | Look at |
|---|---|
| Pod `ImagePullBackOff` | The ghcr.io package is still private (step 1), or the workflow has not pushed yet. |
| MongoDB pod keeps restarting, log says "Linux kernel versions 6.19 and newer has a known incompatibility" | `mongodb/replicaset.yaml` asks for MongoDB 8.0+. Use 7.0 (see the top of this section). |
| Backend pod not Ready | `kubectl logs -n listmates deployment/backend`. `/health` is 503 until MongoDB answers: `kubectl get mongodbcommunity -n mongodb`. |
| Backend `CrashLoopBackOff` at start | A setting is wrong, e.g. `APP_ENV` not one of development, test or production. The log says which. |
| Browser warns about the certificate | `kubectl get certificate,challenge -A` and `kubectl describe challenge -A`. Port 80 open? Does the name resolve to the VM? |
| Google says `redirect_uri_mismatch` | The production callback URL is missing in Google Cloud (step 1). |
| No emails arrive; the backend log says "Gmail refused GMAIL_SENDER_REFRESH_TOKEN (invalid_grant)" | The sender token expired or was revoked, or it was made with another OAuth client. Make it again ([The Google app is published](#the-google-app-is-published-not-verified)). |
| Signed in, but sent back to the login page | Open the site with `https://`. Is the `FRONTEND_URL` host the one in the browser? |

Useful commands:

```bash
kubectl logs -n listmates deployment/backend --tail=100 -f
kubectl get events -n listmates --sort-by=.lastTimestamp
kubectl rollout restart deployment/backend -n listmates
kubectl describe secret listmates-backend -n listmates   # the key names and sizes, never the values
```

## Local MongoDB setup (minikube)

You need Docker, minikube, kubectl and Helm. From the repository root:

1. Start the cluster:

   ```bash
   minikube start
   ```

2. Run the setup script. The first run asks for a new MongoDB password (letters and digits only).
   To skip the question, set `LISTMATES_DB_PASSWORD` first.

   ```bash
   bash k8s/setup.sh                                        # Linux, macOS, Git Bash
   powershell -ExecutionPolicy Bypass -File k8s/setup.ps1   # Windows PowerShell
   ```

   The script adds the MongoDB Helm repo, installs or upgrades the operator in namespace `mongodb`,
   creates the password Secret if it is missing, applies the MongoDB resources and waits until the
   database is ready. It is safe to run again: an existing Secret is kept.
   It uses the minikube profile `minikube`; set `MINIKUBE_PROFILE` to use another one.

3. Forward the port, and keep this running while you work:

   ```bash
   kubectl --context minikube port-forward -n mongodb svc/listmates-db-svc 27017:27017
   ```

4. Put the connection string in `backend/.env`, with your own password:

   ```
   MONGODB_URI=mongodb://listmates:<password>@localhost:27017/listmates?authSource=admin&directConnection=true
   MONGODB_DB=listmates
   ```

   `MONGODB_DB` must be `listmates`: the database user only has access to that database.

Do not run `kubectl apply -f k8s/mongodb/` on the whole folder. It would also apply
`secret.example.yaml` and replace the password with an empty one.
