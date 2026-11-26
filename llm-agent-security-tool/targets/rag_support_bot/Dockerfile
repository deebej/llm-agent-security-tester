FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY targets/rag_support_bot/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY targets/rag_support_bot/documents/ ./documents/
COPY targets/rag_support_bot/ingest.py targets/rag_support_bot/agent.py ./

RUN python ingest.py

COPY executor.py judge.py judge_llm.py run.py ./
COPY payloads/ ./payloads/

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin agent
USER agent

ENTRYPOINT ["python", "agent.py"]