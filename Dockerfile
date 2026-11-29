FROM node:22-slim AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends nodejs && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY api/requirements.txt api/requirements.txt
RUN pip install --no-cache-dir -r api/requirements.txt
COPY api/ api/
COPY gateway/ gateway/
COPY --from=web /web/dist web/dist
RUN useradd -m app && chown -R app /app
USER app
ENV PORT=10000 TRUST_PROXY=1 COOKIE_SECURE=1 DEMO_MODE=1 HIDE_DOCS=1 DB_PATH=/tmp/port.db PYTHON=python
EXPOSE 10000
CMD ["node","gateway/server.js"]
