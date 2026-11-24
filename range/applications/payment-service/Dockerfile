FROM python:3.12-slim@sha256:646fb0bca3dd3ea1bcc6feb72c17ed16eed6e10cffc732fcc1478bd3e7f02d7b

ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.title="VajraMesh payment service" \
      org.opencontainers.image.source="https://github.com/lakshaywalia666/vajramesh-resilience-control-plane" \
      org.opencontainers.image.revision="${SOURCE_REVISION}" \
      org.opencontainers.image.version="0.5.0"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY payment_service/ payment_service/
COPY tests/ tests/
RUN python -m unittest discover -s tests -v \
    && addgroup --system payment \
    && adduser --system --ingroup payment --uid 10001 payment

USER 10001:10001
EXPOSE 8081
CMD ["python", "-m", "payment_service"]
