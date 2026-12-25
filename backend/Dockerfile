# One image for the three backend processes (plan.md, Deployment & Operations):
#
#   api     docker run IMAGE
#           Uvicorn, 4 workers by default (WEB_CONCURRENCY), port 8000. Run 2 containers.
#   worker  docker run IMAGE celery -A app.worker.celery_app worker --loglevel=info --concurrency=2
#   beat    docker run IMAGE celery -A app.worker.celery_app beat --loglevel=info --schedule=/tmp/celerybeat-schedule
#           Run exactly one beat container, or every scheduled job runs more than once.
#
# Settings come from environment variables at run time (backend/.env.example lists them).
# No .env file is copied into the image (constitution Principle II).
#
# Build from the backend folder:  docker build -t trending-shorts-backend backend

# --- Build stage: install the locked dependencies into a virtual environment ---
FROM python:3.12-slim-trixie AS build

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /app

# Dependencies first, so code changes do not reinstall them. --frozen fails the build if
# uv.lock does not match pyproject.toml; --no-dev leaves out the test and lint tools.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# --- Runtime stage: Python, the virtual environment and the code, nothing else ---
FROM python:3.12-slim-trixie AS runtime

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    WEB_CONCURRENCY=4

RUN groupadd --system app && useradd --system --gid app --no-create-home app

WORKDIR /app
COPY --from=build /app/.venv /app/.venv
# Everything in backend/ except what .dockerignore leaves out (tests, secrets, caches).
COPY . .

USER app
EXPOSE 8000

# Uvicorn reads the worker count from WEB_CONCURRENCY. --proxy-headers takes the client
# address from the load balancer; FORWARDED_ALLOW_IPS names which proxies to trust.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
