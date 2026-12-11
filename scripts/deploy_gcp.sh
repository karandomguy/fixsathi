#!/bin/bash
# Deploy FixSathi to Google Cloud (us-central1). Owner: Karan. Run from the repo root on a machine
# with gcloud logged in and Docker running. Safe to re-run: finished steps are skipped.
#
#   bash scripts/deploy_gcp.sh            # everything (first time ~15 min, mostly Cloud SQL creation)
#   bash scripts/deploy_gcp.sh app        # only rebuild + redeploy the service (~4 min)
#   bash scripts/deploy_gcp.sh data       # only copy the local database (chunks + seeds) to Cloud SQL
#
# What it creates (all in the project from .env):
#   Cloud SQL  fixsathi-db   Postgres 16 + pgvector, smallest tier (db-f1-micro)
#   Secret     fixsathi-database-url   the connection string (password generated here, never printed)
#   Cloud Run  fixsathi      backend + phone page (/j/4821) + senior engineer page (/console/)
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
STEP=${1:-all}
PROJECT=${GOOGLE_CLOUD_PROJECT:?set GOOGLE_CLOUD_PROJECT in .env}
REGION=us-central1
INSTANCE=fixsathi-db
SERVICE=fixsathi
SECRET=fixsathi-database-url
CONN="$PROJECT:$REGION:$INSTANCE"
gcloud config set project "$PROJECT" >/dev/null
NUMBER=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
RUN_SA="$NUMBER-compute@developer.gserviceaccount.com"

step() { echo; echo "== $*"; }

database() {
  step "1/4 Cloud SQL instance $INSTANCE (Postgres 16, db-f1-micro)"
  if gcloud sql instances describe "$INSTANCE" >/dev/null 2>&1; then echo "exists"
  else
    echo "creating, this takes about 10 minutes..."
    gcloud sql instances create "$INSTANCE" --database-version=POSTGRES_16 --edition=ENTERPRISE \
      --tier=db-f1-micro --region="$REGION" --storage-size=10 --storage-auto-increase --quiet
  fi
  gcloud sql databases describe fixsathi --instance="$INSTANCE" >/dev/null 2>&1 \
    || gcloud sql databases create fixsathi --instance="$INSTANCE" --quiet
  if ! gcloud secrets describe "$SECRET" >/dev/null 2>&1; then
    PASS=$(openssl rand -hex 20)
    gcloud sql users create fixsathi --instance="$INSTANCE" --password="$PASS" --quiet
    printf 'postgresql://fixsathi:%s@/fixsathi?host=/cloudsql/%s' "$PASS" "$CONN" \
      | gcloud secrets create "$SECRET" --data-file=- --replication-policy=automatic --quiet
    echo "database user created; connection string stored in Secret Manager ($SECRET)"
  else echo "database user and secret exist"; fi
}

permissions() {
  step "2/4 permissions for the Cloud Run service account"
  for role in roles/aiplatform.user roles/cloudsql.client roles/secretmanager.secretAccessor \
              roles/cloudbuild.builds.builder roles/artifactregistry.writer roles/storage.objectAdmin roles/logging.logWriter; do
    gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$RUN_SA" --role="$role" \
      --condition=None --quiet >/dev/null && echo "ok $role"
  done
}

proxy_url() {   # local connection to Cloud SQL through the Auth Proxy on port 5434
  local pass
  pass=$(gcloud secrets versions access latest --secret="$SECRET" | sed -E 's#postgresql://fixsathi:([^@]+)@.*#\1#')
  echo "postgresql://fixsathi:$pass@127.0.0.1:5434/fixsathi"
}

data() {
  step "3/4 copy the local database (schema, knowledge chunks, mock systems) to Cloud SQL"
  command -v cloud-sql-proxy >/dev/null || {
    echo "installing cloud-sql-proxy (Homebrew)"; brew install cloud-sql-proxy; }
  cloud-sql-proxy --port 5434 "$CONN" >/tmp/fixsathi-proxy.log 2>&1 &
  local PROXY=$!; trap 'kill $PROXY 2>/dev/null' RETURN
  sleep 4
  local URL; URL=$(proxy_url)
  local DOCKER_URL=${URL/127.0.0.1/host.docker.internal}
  docker compose up -d db >/dev/null
  echo "dumping local data (session logs excluded) and loading it into Cloud SQL..."
  docker compose exec -T db pg_dump -U fixsathi -d fixsathi --no-owner --no-acl --clean --if-exists \
      --exclude-table-data=sessions --exclude-table-data=turns --exclude-table-data=audit_log \
    | docker compose exec -T db psql -q "$DOCKER_URL" >/dev/null   # errors still print; counts checked below
  DATABASE_URL="$URL" python db/seed_db.py
  docker compose exec -T db psql -At "$DOCKER_URL" \
    -c "select 'chunks: ' || count(*) from chunks" -c "select 'job cards: ' || count(*) from job_cards"
}

app() {
  step "4/4 build and deploy the Cloud Run service (~4 min)"
  gcloud run deploy "$SERVICE" --source . --region "$REGION" --quiet \
    --allow-unauthenticated \
    --add-cloudsql-instances "$CONN" \
    --set-secrets "DATABASE_URL=$SECRET:latest" \
    --set-env-vars "GOOGLE_CLOUD_PROJECT=$PROJECT,GOOGLE_CLOUD_LOCATION=$REGION,GOOGLE_GENAI_USE_VERTEXAI=True,LIVE_MODEL=${LIVE_MODEL:-gemini-3.8-live},EMBEDDING_MODEL=${EMBEDDING_MODEL:-gemini-embedding-001},SEARCH=db,ACTIONS=db,VAD_SILENCE_MS=${VAD_SILENCE_MS:-600},MANUAL_TITLE=${MANUAL_TITLE:-Service manual}" \
    --timeout 3600 --session-affinity --min-instances 1 --max-instances 2 --cpu 1 --memory 1Gi
  local URL; URL=$(gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')
  echo
  echo "Deployed: $URL"
  echo "  technician phone page:   $URL/j/4821"
  echo "  senior engineer page:    $URL/console/"
  echo "  latency numbers:         $URL/metrics/latency"
  echo "  health:                  $(curl -s "$URL/health")"
}

case "$STEP" in
  all)  database; permissions; data; app ;;
  data) data ;;
  app)  app ;;
  *) echo "usage: bash scripts/deploy_gcp.sh [all|data|app]"; exit 1 ;;
esac
