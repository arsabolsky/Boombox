FROM python:3.13-slim

# uv installs the Python packages listed in pyproject.toml / uv.lock.
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/uv

# ShellCheck checks the bash fix scripts OpenAI writes (analysis/checks.py).
RUN apt-get update && apt-get install -y --no-install-recommends shellcheck && rm -rf /var/lib/apt/lists/*

# Show print() output in `docker compose logs` right away.
ENV PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked
# The GitHub Copilot runtime (only used when AI_PROVIDER or TRIAGE_PROVIDER is "copilot").
# Downloaded now so the first Copilot call doesn't have to; no Node.js or Copilot CLI needed.
RUN uv run --locked python -m copilot download-runtime
COPY . .

CMD ["uv", "run", "--locked", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
