# syntax=docker/dockerfile:1
# Contexto de build: raíz del monorepo (necesita shared/ y db/).
ARG PYTHON_IMAGE=python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

FROM ${PYTHON_IMAGE} AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

FROM base AS builder
WORKDIR /build
COPY backend/requirements.lock ./requirements.lock
# Dependencias fijadas por hash (SEG-24).
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --require-hashes -r requirements.lock
COPY shared/qhawai_features ./shared
COPY backend ./backend
RUN /opt/venv/bin/pip install --no-deps --no-build-isolation ./shared ./backend

FROM base AS final
RUN useradd --system --uid 10001 --no-create-home qhawai
COPY --from=builder /opt/venv /opt/venv
COPY db /app/db
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /app
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"
CMD ["uvicorn", "qhawai.adaptadores.entrada.api.app:crear_app", "--factory", \
     "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
