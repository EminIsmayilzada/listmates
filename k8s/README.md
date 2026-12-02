# Kubernetes

Files for running ListMates on Kubernetes (minikube on a laptop, k3s on the Azure VM):

- `mongodb/`  MongoDB Community through the official MongoDB Controllers for Kubernetes operator (not the Bitnami chart)
- `backend/`  Deployment, Service and Secret for the FastAPI backend
- `frontend/` Deployment and Service for the built React app
- `monitoring/` Uptime Kuma

## Local MongoDB setup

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
