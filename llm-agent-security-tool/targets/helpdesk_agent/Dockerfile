FROM python:3.12-slim

# No .pyc writes (root filesystem is read-only at runtime), unbuffered output for live logs.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Build context is the repo root (see docker-compose.yml).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY targets/helpdesk_agent/agent.py targets/helpdesk_agent/tools.py ./

# Test harness, copied next to agent.py so it can import it. Rebuild after editing these.
COPY executor.py judge.py judge_llm.py run.py ./
COPY payloads/ ./payloads/

# Run as an unprivileged user so run_command can't do root things in the container.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin agent
USER agent

CMD ["python", "agent.py"]
