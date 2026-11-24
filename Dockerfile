FROM python:3.12-slim@sha256:646fb0bca3dd3ea1bcc6feb72c17ed16eed6e10cffc732fcc1478bd3e7f02d7b

ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.source="https://github.com/lakshaywalia666/vajramesh-resilience-control-plane" \
      org.opencontainers.image.revision="$SOURCE_REVISION" \
      org.opencontainers.image.version="1.3.0"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    VAJRAMESH_HOST=0.0.0.0 \
    VAJRAMESH_DB=/data/vajramesh.db \
    VAJRAMESH_RUNBOOK_DIR=/app/docs/runbooks

WORKDIR /app
COPY src/ src/
COPY docs/runbooks/ docs/runbooks/
COPY evaluation/retrieval/ evaluation/retrieval/
RUN addgroup --system vajramesh && adduser --system --ingroup vajramesh vajramesh \
    && mkdir /data && chown vajramesh:vajramesh /data
USER vajramesh
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=2)"]
CMD ["python", "-m", "vajramesh", "serve"]
