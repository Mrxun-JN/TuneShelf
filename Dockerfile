FROM node:24-bookworm-slim AS frontend
WORKDIR /web
COPY web/package*.json ./
RUN npm ci --no-fund --no-audit
COPY web/ ./
RUN npm run build

FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Asia/Shanghai
WORKDIR /app
COPY requirements.txt ./
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates tzdata \
    && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir -r requirements.txt
COPY suite.py config.py main.py library.py catalog.py baseline.json ./
COPY web/server.py web/sources.py config.py /webroot/app/
COPY --from=frontend /web/dist/ /webroot/app/dist/
COPY commute/rotate.py /triproot/app/
EXPOSE 9528
CMD ["python","/app/suite.py"]
