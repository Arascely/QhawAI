# syntax=docker/dockerfile:1
# Contexto de build: carpeta ml-service/. Los modelos NO se copian: se montan como volumen
# (escritura solo en ml-estandar, que entrena versiones nuevas; ADR-33).
ARG PYTHON_IMAGE=python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

FROM ${PYTHON_IMAGE} AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

FROM base AS builder
WORKDIR /build
COPY requirements.lock ./
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --require-hashes -r requirements.lock
COPY pyproject.toml ./
COPY src ./src
RUN /opt/venv/bin/pip install --no-deps --no-build-isolation .

FROM base AS final
RUN useradd --system --uid 10001 --no-create-home qhawai
COPY --from=builder /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    MODELOS_DIR=/modelos
WORKDIR /app
USER 10001
EXPOSE 8001
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=2).status == 200 else 1)"
CMD ["uvicorn", "qhawai_ml.api:crear_app", "--factory", "--host", "0.0.0.0", "--port", "8001"]
