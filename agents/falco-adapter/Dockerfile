FROM python:3.12-slim@sha256:646fb0bca3dd3ea1bcc6feb72c17ed16eed6e10cffc732fcc1478bd3e7f02d7b

ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.source="https://github.com/lakshaywalia666/vajramesh-resilience-control-plane" \
      org.opencontainers.image.revision="$SOURCE_REVISION" \
      org.opencontainers.image.version="0.2.0"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app
COPY falco_adapter/ falco_adapter/
COPY tests/ tests/
RUN python -m unittest discover -s tests -v \
    && addgroup --system falco-adapter \
    && adduser --system --ingroup falco-adapter --uid 10001 falco-adapter

USER 10001:10001
EXPOSE 8766
CMD ["python", "-m", "falco_adapter"]
