# CNSTRUCT API — production container (Fly.io).
#
# Serves the same FastAPI app (api.main:app) the desktop sidecar runs, but as a
# proper multi-user web server: binds 0.0.0.0, no parent-PID watchdog, gunicorn
# with uvicorn workers. The rebar engine is copied unmodified.
FROM python:3.12-slim

# Runtime libs for numpy/matplotlib + fonts so diagram/PDF text renders.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgomp1 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MPLBACKEND=Agg \
    PORT=8080

WORKDIR /app

# Install dependencies first so this layer caches across code changes.
COPY api/requirements.txt api/requirements.txt
COPY api/requirements-server.txt api/requirements-server.txt
RUN pip install --no-cache-dir -r api/requirements-server.txt

# Only the code the API imports (keeps the image small; see .dockerignore).
COPY api/ api/
COPY vistadetail/ vistadetail/
COPY web/ web/
COPY static/ static/

EXPOSE 8080

# Multiple workers so the per-process matplotlib/diagram lock is not a single
# global bottleneck. Bump --workers and the Fly vm memory together if needed.
CMD ["sh", "-c", "gunicorn api.main:app -k uvicorn.workers.UvicornWorker -b 0.0.0.0:${PORT} --workers 2 --timeout 120"]
