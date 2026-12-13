
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    openssh-client sshpass git && \
    rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Ansible collections
COPY requirements.yml .
RUN ansible-galaxy collection install \
    -r /app/requirements.yml \
    -p /usr/share/ansible/collections

# Copy application files
COPY src/ ./src/
COPY playbooks/ ./playbooks/
COPY inventories/ ./inventories/
COPY logs/ ./logs/

# Create non-root user and directories
RUN useradd -m -u 1000 appuser && \
    mkdir -p /app/data/backups /app/logs && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=5s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

# Start FastAPI
CMD ["uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000"]
