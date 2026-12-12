FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       openssh-client \
       sshpass \
       git \
       libssh-4 \
       ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements.yml ./

RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt \
    && python -m pip check \
    && ansible-galaxy collection install \
       -r requirements.yml \
       -p /usr/share/ansible/collections

RUN groupadd --system appuser \
    && useradd --system --create-home \
       --gid appuser appuser

COPY --chown=appuser:appuser src/ /app/src/
COPY --chown=appuser:appuser playbooks/ /app/playbooks/
COPY --chown=appuser:appuser inventories/ /app/inventories/

RUN mkdir -p /app/data/backups /app/logs \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s \
    --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000"]
