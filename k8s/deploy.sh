#!/usr/bin/env bash
# Deploys the whole of ListMates on the k3s server (k8s/README.md). Safe to run again: run it for
# every update (new images on ghcr.io, a changed backend/.env.production, changed manifests).
#
#   ACME_EMAIL=you@example.com bash k8s/deploy.sh
#
# Settings (environment variables):
#   APP_HOST    the app's host name    (default: listmates-g7.austriaeast.cloudapp.azure.com)
#   KUMA_HOST   Uptime Kuma's host     (default: 74.148.50.37.nip.io)
#   ACME_EMAIL  Let's Encrypt account email; needed until the ClusterIssuer exists
#   ENV_FILE    the backend settings   (default: backend/.env.production)
#   LISTMATES_DB_PASSWORD  first run only: the MongoDB password (asked for, or generated, if unset)
set -euo pipefail

APP_HOST="${APP_HOST:-listmates-g7.austriaeast.cloudapp.azure.com}"
KUMA_HOST="${KUMA_HOST:-74.148.50.37.nip.io}"
ACME_EMAIL="${ACME_EMAIL:-}"
export APP_HOST KUMA_HOST ACME_EMAIL  # envsubst reads them from the environment

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
ENV_FILE="${ENV_FILE:-$REPO_DIR/backend/.env.production}"

APP_NAMESPACE=listmates
DB_NAMESPACE=mongodb
DB_SECRET=listmates-db-password
BACKEND_SECRET=listmates-backend
# The in-cluster MongoDB (k8s/mongodb/replicaset.yaml): the operator names the replica set after the
# resource (listmates-db) and its pods <name>-0 behind the headless Service <name>-svc.
DB_HOST="listmates-db-0.listmates-db-svc.$DB_NAMESPACE.svc.cluster.local:27017"
DB_OPTIONS="authSource=admin&replicaSet=listmates-db"

fail() { echo "Error: $*" >&2; exit 1; }
step() { echo; echo "==> $*"; }

# --- 1. Tools and cluster --------------------------------------------------------------------------

step "Checking the tools and the cluster"
for tool in kubectl helm envsubst base64; do
  command -v "$tool" >/dev/null || fail "$tool is not installed (envsubst: sudo apt install gettext-base)."
done
# k3s writes its kubeconfig here. kubectl from k3s finds it by itself, helm does not.
if [[ -z "${KUBECONFIG:-}" && ! -f "$HOME/.kube/config" && -r /etc/rancher/k3s/k3s.yaml ]]; then
  export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
fi
kubectl cluster-info >/dev/null 2>&1 \
  || fail "kubectl cannot reach the cluster. Set up ~/.kube/config as in k8s/README.md."
for host in "$APP_HOST" "$KUMA_HOST"; do
  [[ "$host" =~ ^[A-Za-z0-9.-]+$ ]] || fail "\"$host\" is not a host name (no https://, no path)."
done
echo "App:         https://$APP_HOST"
echo "Uptime Kuma: https://$KUMA_HOST"

# --- 2. The backend settings file ------------------------------------------------------------------

step "Checking $ENV_FILE"
[[ -f "$ENV_FILE" ]] || fail "$ENV_FILE is missing. Copy backend/.env.production.example and fill it in."

# kubectl --from-env-file takes everything after "=" literally, so catch what would end up inside a
# value. Values are never printed: they are secrets.
blank_or_comment_re='^[[:space:]]*(#.*)?$'
key_re='^[A-Za-z_][A-Za-z0-9_]*='
inline_comment_re='[[:space:]]#'
quoted_re="^[\"']"
padded_re='^[[:space:]]|[[:space:]]$'
line_number=0
while IFS= read -r line || [[ -n "$line" ]]; do
  line_number=$((line_number + 1))
  line="${line%$'\r'}"  # Windows line endings: removed when the Secret is made
  if [[ "$line" =~ $blank_or_comment_re ]]; then
    continue
  fi
  if ! [[ "$line" =~ $key_re ]]; then
    fail "$ENV_FILE line $line_number is not KEY=value."
  fi
  key="${line%%=*}"
  value="${line#*=}"
  if [[ "$value" =~ $inline_comment_re ]]; then
    fail "$ENV_FILE line $line_number ($key): remove the comment after the value (it would become part of it)."
  fi
  if [[ "$value" =~ $quoted_re ]]; then
    fail "$ENV_FILE line $line_number ($key): remove the quotes (they would become part of the value)."
  fi
  if [[ "$value" =~ $padded_re ]]; then
    fail "$ENV_FILE line $line_number ($key): remove the spaces around the value."
  fi
done < "$ENV_FILE"

# The value of KEY in the file (the last one wins, as in kubectl), or "".
env_value() { grep -E "^$1=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- | tr -d '\r' || true; }
for key in JWT_SECRET GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET; do
  [[ -n "$(env_value "$key")" ]] || fail "$key is empty in $ENV_FILE (sign-in needs it)."
done
echo "OK."

# --- 3. cert-manager and the Let's Encrypt ClusterIssuer -------------------------------------------

step "cert-manager"
if helm status cert-manager -n cert-manager >/dev/null 2>&1; then
  echo "Already installed."
else
  helm repo add jetstack https://charts.jetstack.io --force-update
  helm upgrade --install cert-manager jetstack/cert-manager \
    -n cert-manager --create-namespace --set crds.enabled=true --wait --timeout 5m
fi

step "ClusterIssuer letsencrypt-prod"
if [[ -n "$ACME_EMAIL" ]]; then
  [[ "$ACME_EMAIL" == *@*.* ]] || fail "ACME_EMAIL \"$ACME_EMAIL\" is not an email address."
  # Right after the install, cert-manager's webhook can need a moment before it accepts resources.
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    if envsubst '${ACME_EMAIL}' < "$SCRIPT_DIR/cert-manager/cluster-issuer.yaml" | kubectl apply -f -; then
      break
    fi
    if [[ $attempt == 10 ]]; then
      fail "cert-manager does not accept the ClusterIssuer. Check: kubectl get pods -n cert-manager"
    fi
    echo "cert-manager is not ready yet, trying again in 10 s..."
    sleep 10
  done
elif kubectl get clusterissuer letsencrypt-prod >/dev/null 2>&1; then
  echo "Already there (set ACME_EMAIL to change its email)."
else
  fail "set ACME_EMAIL (your email, for Let's Encrypt) for the first run."
fi

# --- 4. MongoDB --------------------------------------------------------------------------------------

step "MongoDB operator"
kubectl apply -f "$SCRIPT_DIR/mongodb/namespace.yaml"
if helm status mongodb-kubernetes -n "$DB_NAMESPACE" >/dev/null 2>&1; then
  echo "Already installed."
else
  helm repo add mongodb https://mongodb.github.io/helm-charts --force-update
  helm upgrade --install mongodb-kubernetes mongodb/mongodb-kubernetes \
    -n "$DB_NAMESPACE" --wait --timeout 5m
fi

step "MongoDB password"
if kubectl get secret "$DB_SECRET" -n "$DB_NAMESPACE" >/dev/null 2>&1; then
  echo "Secret $DB_SECRET already exists, keeping it."
else
  password="${LISTMATES_DB_PASSWORD:-}"
  if [[ -z "$password" && -t 0 ]]; then
    read -r -s -p "New MongoDB password (letters and digits only; Enter = generate one): " password
    echo
  fi
  if [[ -z "$password" ]]; then
    random_characters="$(head -c 512 /dev/urandom | LC_ALL=C tr -dc 'A-Za-z0-9')"  # about 120 of them
    password="${random_characters:0:32}"
    unset random_characters
    echo "Generated a password. Nobody needs to type it: the backend gets it through its Secret."
  fi
  [[ "$password" =~ ^[A-Za-z0-9]+$ ]] || fail "the password must contain only letters and digits."
  # Through stdin, so the password is not visible in the process list.
  kubectl create -f - <<YAML
apiVersion: v1
kind: Secret
metadata:
  name: $DB_SECRET
  namespace: $DB_NAMESPACE
type: Opaque
stringData:
  password: "$password"
YAML
  unset password
fi

step "MongoDB replica set"
# Not "apply -f mongodb/": that would also apply secret.example.yaml and empty the password.
kubectl apply -f "$SCRIPT_DIR/mongodb/replicaset.yaml"
echo "Waiting until it runs (the first run downloads images)..."
kubectl wait mongodbcommunity/listmates-db -n "$DB_NAMESPACE" \
  --for='jsonpath={.status.phase}=Running' --timeout=10m \
  || fail "MongoDB is not ready. Check: kubectl get pods -n $DB_NAMESPACE"

# --- 5. The backend's Secret -------------------------------------------------------------------------

step "Secret $BACKEND_SECRET (from $(basename "$ENV_FILE"))"
kubectl apply -f "$SCRIPT_DIR/app/namespace.yaml"
secret_file="$(mktemp)"
trap 'rm -f "$secret_file"' EXIT
chmod 600 "$secret_file"
tr -d '\r' < "$ENV_FILE" > "$secret_file"
if [[ -z "$(env_value MONGODB_URI)" ]]; then
  db_password="$(kubectl get secret "$DB_SECRET" -n "$DB_NAMESPACE" -o jsonpath='{.data.password}' | base64 -d)"
  sed -i '/^MONGODB_URI=/d' "$secret_file"
  echo "MONGODB_URI=mongodb://listmates:$db_password@$DB_HOST/listmates?$DB_OPTIONS" >> "$secret_file"
  unset db_password
  echo "MONGODB_URI: the in-cluster MongoDB ($DB_HOST)."
else
  echo "MONGODB_URI: the one in $(basename "$ENV_FILE")."
fi
# Server-side apply: creates or updates it, and removes keys that were taken out of the file.
kubectl create secret generic "$BACKEND_SECRET" -n "$APP_NAMESPACE" \
  --from-env-file="$secret_file" --dry-run=client -o yaml \
  | kubectl apply --server-side --force-conflicts --field-manager=listmates-deploy -f - >/dev/null
rm -f "$secret_file"
echo "Updated."

# --- 6. The app and Uptime Kuma ----------------------------------------------------------------------

render() {
  local rendered
  rendered="$(envsubst '${APP_HOST} ${KUMA_HOST}' < "$1")"
  [[ "$rendered" != *'${'* ]] || fail "$1 still has a \${...} after envsubst."
  printf '%s\n' "$rendered"
}

step "Applying k8s/app and k8s/monitoring"
for file in backend.yaml frontend.yaml ingress.yaml; do
  render "$SCRIPT_DIR/app/$file" | kubectl apply -f -
done
render "$SCRIPT_DIR/monitoring/uptime-kuma.yaml" | kubectl apply -f -

# The images are tagged "latest" and the backend reads its Secret only at start, so restart both to
# pull the newest images and pick up a changed .env.production.
kubectl rollout restart deployment/backend deployment/frontend -n "$APP_NAMESPACE"

step "Waiting for the rollouts"
wait_for() {  # namespace deployment
  kubectl rollout status "deployment/$2" -n "$1" --timeout=5m \
    || fail "$2 did not start. Check: kubectl get pods -n $1   and   kubectl logs -n $1 deployment/$2
(ImagePullBackOff: are the ghcr.io packages public yet? See k8s/README.md.)"
}
wait_for "$APP_NAMESPACE" backend
wait_for "$APP_NAMESPACE" frontend
wait_for monitoring uptime-kuma

step "TLS certificates"
# The first certificates take a minute or two. Not fatal: the app runs, and cert-manager keeps trying.
certificates_ready=true
kubectl wait certificate/listmates-tls -n "$APP_NAMESPACE" --for=condition=Ready --timeout=3m || certificates_ready=false
kubectl wait certificate/uptime-kuma-tls -n monitoring --for=condition=Ready --timeout=3m || certificates_ready=false
if [[ "$certificates_ready" == false ]]; then
  echo "Not all certificates are ready yet. See why with:"
  echo "  kubectl get certificate,certificaterequest,order,challenge -A"
  echo "  kubectl describe challenge -A"
fi

cat <<INFO

Done.
  App:          https://$APP_HOST
  Health:       https://$APP_HOST/health
  Uptime Kuma:  https://$KUMA_HOST   (first visit: create the admin account)

Check the pods:  kubectl get pods -n $APP_NAMESPACE   and   kubectl get pods -n monitoring
INFO
