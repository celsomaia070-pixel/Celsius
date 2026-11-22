FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Ship only runtime source directories; no personal datasets, secrets or .git.
# .dockerignore additionally rejects sensitive files nested in these directories.
COPY main.py ./
COPY core/ ./core/
COPY ai/ ./ai/
COPY processors/ ./processors/
COPY workers/ ./workers/
COPY ui/ ./ui/
COPY integrations/ ./integrations/
COPY logo/ ./logo/

RUN groupadd --system celsius && useradd --system --gid celsius --home-dir /app --shell /usr/sbin/nologin celsius \
    && mkdir -p /app/data /app/resources /app/models /app/logs \
    && chown -R celsius:celsius /app/data /app/resources /app/models /app/logs

# No root privileges are required to run the application or its web API.
USER celsius:celsius

EXPOSE 8790

# Only the container's own healthcheck disables verification of its local
# self-signed certificate. Do not disable TLS verification for external clients.
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl --fail --silent --show-error --insecure https://localhost:8790/api/v1/health || exit 1

# Outside-loopback serving is an explicit opt-in with HTTPS enforced by Celsius.
CMD ["python", "-m", "core.web_api", "--host", "0.0.0.0", "--port", "8790", "--allow-lan"]
