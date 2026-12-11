# FixSathi: one Cloud Run service serving the voice backend and both web pages on one HTTPS origin.
#   /j/<job id>  technician phone page    /console/  senior engineer page    /ws/session  voice

# ---- 1. build the two web pages
FROM node:20-slim AS web
WORKDIR /web
COPY frontend/app/package.json frontend/app/package-lock.json app/
RUN cd app && npm ci --no-audit --no-fund
COPY frontend/supervisor/package.json frontend/supervisor/package-lock.json supervisor/
RUN cd supervisor && npm ci --no-audit --no-fund
COPY frontend/app app
COPY frontend/supervisor supervisor
RUN cd app && npm run build
RUN cd supervisor && npx tsc -b && npx vite build --base=/console/

# ---- 2. the backend
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY contracts contracts
COPY backend backend
COPY db db
COPY scripts scripts
COPY --from=web /web/app/dist frontend/app/dist
COPY --from=web /web/supervisor/dist frontend/supervisor/dist
# Cloud Run sets PORT; one worker keeps each voice session on one process
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
