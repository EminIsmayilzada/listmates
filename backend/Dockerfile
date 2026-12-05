# ListMates API (FastAPI). Build from the repository root:
#   docker build -t listmates-backend backend
# Settings come from environment variables (backend/.env.example lists them); no .env is copied in.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# A user without a login shell; numeric so Kubernetes' runAsNonRoot can check it.
RUN groupadd --gid 10001 listmates \
    && useradd --uid 10001 --gid listmates --no-create-home --shell /usr/sbin/nologin listmates

WORKDIR /app

# Requirements first, so a code change does not reinstall them.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Only the application code (with app/games/data and app/templates); no tests, scripts or .env.
COPY app ./app

USER 10001:10001
EXPOSE 8000

# --proxy-headers: behind the Ingress, trust X-Forwarded-Proto/For, so the app sees https and the
# real client address. --forwarded-allow-ips=*: the proxy's address is not fixed in the cluster.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
