#!/usr/bin/env bash
# Sets up MongoDB for ListMates on minikube. Safe to run again.
# Password: set LISTMATES_DB_PASSWORD, or type it when asked (first run only).
set -euo pipefail

NAMESPACE=mongodb
SECRET=listmates-db-password
CONTEXT="${MINIKUBE_PROFILE:-minikube}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

fail() { echo "Error: $*" >&2; exit 1; }
# Always use the minikube cluster, whatever the current kubectl context is.
kube() { kubectl --context "$CONTEXT" "$@"; }

for tool in minikube kubectl helm; do
  command -v "$tool" >/dev/null || fail "$tool is not installed or not on PATH."
done

echo "Checking minikube..."
minikube status -p "$CONTEXT" >/dev/null || fail "minikube is not running. Start it with: minikube start -p $CONTEXT"

echo "Adding the MongoDB Helm repo..."
helm repo add mongodb https://mongodb.github.io/helm-charts --force-update
helm repo update mongodb

# Relative paths work for kubectl on Windows (Git Bash) too.
cd "$SCRIPT_DIR"
kube apply -f mongodb/namespace.yaml

echo "Installing the operator..."
helm upgrade --install mongodb-kubernetes mongodb/mongodb-kubernetes \
  --kube-context "$CONTEXT" -n "$NAMESPACE" --wait --timeout 5m

existing="$(kube get secret "$SECRET" -n "$NAMESPACE" --ignore-not-found -o name)"
if [[ -n "$existing" ]]; then
  echo "Secret $SECRET already exists, keeping it."
else
  password="${LISTMATES_DB_PASSWORD:-}"
  if [[ -z "$password" ]]; then
    read -r -s -p "New MongoDB password (letters and digits only): " password \
      || fail "no password given. Set LISTMATES_DB_PASSWORD or run in a terminal."
    echo
  fi
  [[ "$password" =~ ^[A-Za-z0-9]+$ ]] || fail "the password must contain only letters and digits."
  # Sent through stdin so the password is not visible in the process list.
  kube create -f - <<YAML
apiVersion: v1
kind: Secret
metadata:
  name: $SECRET
  namespace: $NAMESPACE
type: Opaque
stringData:
  password: "$password"
YAML
fi

# Not "apply -f mongodb/": that would also apply secret.example.yaml and empty the password.
echo "Applying the MongoDB resources..."
kube apply -f mongodb/replicaset.yaml

echo "Waiting for MongoDB (the first run downloads images)..."
kube wait mongodbcommunity/listmates-db -n "$NAMESPACE" \
  --for='jsonpath={.status.phase}=Running' --timeout=10m \
  || fail "MongoDB is not ready. Check: kubectl --context $CONTEXT get pods -n $NAMESPACE"

cat <<INFO

MongoDB is ready. Keep this running in another terminal:
  kubectl --context $CONTEXT port-forward -n $NAMESPACE svc/listmates-db-svc 27017:27017

Connection string (replace <password> with yours):
  mongodb://listmates:<password>@localhost:27017/listmates?authSource=admin&directConnection=true
INFO
