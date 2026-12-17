# syntax=docker/dockerfile:1
# Frontend de producción: build de Vite y archivos estáticos servidos por nginx sin root (:8080).
# Contexto de build: frontend/. Las variables VITE_* se fijan en el build (Vite las incrusta).

FROM node:22-alpine@sha256:2dcba0c1231f6aeb65339ab6c76a46f4c1e5f697de5a48243abdcbf50edbc498 AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY . .
ARG VITE_MODO=api
ARG VITE_API_URL=
ARG VITE_TESELAS_SATELITE=
ARG VITE_TURNSTILE_SITE_KEY=
ENV VITE_MODO=${VITE_MODO} \
    VITE_API_URL=${VITE_API_URL} \
    VITE_TESELAS_SATELITE=${VITE_TESELAS_SATELITE} \
    VITE_TURNSTILE_SITE_KEY=${VITE_TURNSTILE_SITE_KEY}
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.30-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/salud || exit 1
