FROM node:20-alpine AS frontend-builder

WORKDIR /build/frontend

# 先拷贝依赖清单以利用 Docker 层缓存
COPY frontend/package*.json ./
RUN npm install --no-audit --no-fund --loglevel=error

# 构建控制台和文档站静态资源
COPY frontend/ ./
RUN npm run build


FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CELERY_WORKER_CONCURRENCY=1 \
    PORT=8000

WORKDIR /app

# 安装 Python 依赖
COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/requirements.txt

# 复制后端代码
COPY app/ /app/app/
COPY alembic.ini /app/alembic.ini
COPY migrations/ /app/migrations/

# 复制控制台构建产物（由 Vite 输出到 ../app/static）
COPY --from=frontend-builder /build/app/static /app/app/static
# 复制 VitePress 文档站构建产物
COPY --from=frontend-builder /build/app/documentation /app/app/documentation

# Celery refuses to recommend running a worker as root.  The application only
# needs write access to /app for the local Beat schedule file.
RUN groupadd --system app && useradd --system --gid app --home-dir /app app \
    && chown -R app:app /app

USER app

EXPOSE 8000

# API、Celery worker 和 beat 共用一个容器，由轻量进程管理器统一启停。
CMD ["python", "-m", "app.process_manager"]
