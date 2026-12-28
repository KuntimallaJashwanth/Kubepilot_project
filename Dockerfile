# --- Stage 1: Builder ---
FROM python:3.13-slim-trixie AS builder

WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# --- Stage 2: Hardened Runtime ---
FROM python:3.13-slim-trixie AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

# Remove unused base-image setuptools & create non-root user (UID 10001)
RUN /usr/local/bin/python -m pip uninstall -y setuptools 2>/dev/null || true && \
    groupadd --gid 10001 kubepilot && \
    useradd --uid 10001 --gid 10001 --shell /usr/sbin/nologin --no-create-home kubepilot

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --chown=10001:10001 agent/ ./agent/
COPY --chown=10001:10001 k8s/workloads/ ./k8s/workloads/

USER 10001:10001
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)" || exit 1

CMD ["uvicorn", "agent.main:app", "--host", "0.0.0.0", "--port", "8000"]
