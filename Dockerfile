FROM python:3.12-slim

WORKDIR /srv

COPY pyproject.toml ./
RUN pip install --no-cache-dir uv && uv pip install --system --no-cache -r pyproject.toml

COPY app ./app
COPY ingest ./ingest
COPY evals ./evals
COPY data ./data
COPY skills ./skills

# Ingest on start (idempotent), then serve the dashboard
CMD ["sh", "-c", "python -m ingest.pipeline && python -m app.dashboard"]
