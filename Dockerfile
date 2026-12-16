FROM node:22-bookworm-slim AS client
WORKDIR /app
COPY package*.json ./
RUN npm ci --no-audit --no-fund
COPY src ./src
COPY public ./public
COPY index.html tsconfig.json vite.config.js ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MERIDIAN_HOME=/tmp/meridian MERIDIAN_READ_ONLY=1 LOKY_MAX_CPU_COUNT=2 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2
WORKDIR /app
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock && useradd --no-create-home --uid 10001 demo
COPY meridian ./meridian
COPY results ./results
COPY samples ./samples
COPY --from=client /app/dist ./dist
USER 10001
EXPOSE 8741
HEALTHCHECK --interval=30s --timeout=8s --start-period=30s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8741/health',timeout=6)"]
CMD ["python","-m","uvicorn","meridian.api:app","--host","0.0.0.0","--port","8741","--no-access-log","--limit-concurrency","24"]
