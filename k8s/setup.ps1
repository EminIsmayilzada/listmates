# Sets up MongoDB for ListMates on minikube. Safe to run again.
# Password: set $env:LISTMATES_DB_PASSWORD, or type it when asked (first run only).
$ErrorActionPreference = 'Stop'

$Namespace = 'mongodb'
$Secret = 'listmates-db-password'
$Context = if ($env:MINIKUBE_PROFILE) { $env:MINIKUBE_PROFILE } else { 'minikube' }

function Stop-Setup([string]$Message) {
    Write-Host "Error: $Message" -ForegroundColor Red
    exit 1
}

# PowerShell 5.1 does not stop when a native command fails, so check the exit code.
function Invoke-Step([string]$Name, [scriptblock]$Command) {
    & $Command
    if ($LASTEXITCODE -ne 0) { Stop-Setup "$Name failed." }
}

foreach ($tool in 'minikube', 'kubectl', 'helm') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Stop-Setup "$tool is not installed or not on PATH."
    }
}

Write-Host 'Checking minikube...'
minikube status -p $Context | Out-Null
if ($LASTEXITCODE -ne 0) { Stop-Setup "minikube is not running. Start it with: minikube start -p $Context" }

Write-Host 'Adding the MongoDB Helm repo...'
Invoke-Step 'helm repo add' { helm repo add mongodb https://mongodb.github.io/helm-charts --force-update }
Invoke-Step 'helm repo update' { helm repo update mongodb }

# Always use the minikube cluster, whatever the current kubectl context is.
Invoke-Step 'Creating the namespace' { kubectl --context $Context apply -f "$PSScriptRoot/mongodb/namespace.yaml" }

Write-Host 'Installing the operator...'
Invoke-Step 'Installing the operator' {
    helm upgrade --install mongodb-kubernetes mongodb/mongodb-kubernetes --kube-context $Context -n $Namespace --wait --timeout 5m
}

$existing = kubectl --context $Context get secret $Secret -n $Namespace --ignore-not-found -o name
if ($LASTEXITCODE -ne 0) { Stop-Setup 'Could not check the password Secret.' }
if ($existing) {
    Write-Host "Secret $Secret already exists, keeping it."
} else {
    $password = $env:LISTMATES_DB_PASSWORD
    if (-not $password) {
        $secure = Read-Host 'New MongoDB password (letters and digits only)' -AsSecureString
        $password = (New-Object System.Management.Automation.PSCredential('listmates', $secure)).GetNetworkCredential().Password
    }
    if ($password -notmatch '\A[A-Za-z0-9]+\z') { Stop-Setup 'The password must contain only letters and digits.' }
    $manifest = @"
apiVersion: v1
kind: Secret
metadata:
  name: $Secret
  namespace: $Namespace
type: Opaque
stringData:
  password: "$password"
"@
    # Sent through stdin so the password is not visible in the process list.
    Invoke-Step 'Creating the password Secret' { $manifest | kubectl --context $Context create -f - }
}

# Not "apply -f mongodb/": that would also apply secret.example.yaml and empty the password.
Write-Host 'Applying the MongoDB resources...'
Invoke-Step 'Applying the MongoDB resources' { kubectl --context $Context apply -f "$PSScriptRoot/mongodb/replicaset.yaml" }

Write-Host 'Waiting for MongoDB (the first run downloads images)...'
kubectl --context $Context wait mongodbcommunity/listmates-db -n $Namespace '--for=jsonpath={.status.phase}=Running' --timeout=10m
if ($LASTEXITCODE -ne 0) { Stop-Setup "MongoDB is not ready. Check: kubectl --context $Context get pods -n $Namespace" }

Write-Host @"

MongoDB is ready. Keep this running in another terminal:
  kubectl --context $Context port-forward -n $Namespace svc/listmates-db-svc 27017:27017

Connection string (replace <password> with yours):
  mongodb://listmates:<password>@localhost:27017/listmates?authSource=admin&directConnection=true
"@
