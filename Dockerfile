FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY web/package*.json ./
RUN npm ci --ignore-scripts
COPY web/ .
# Screenshots captured under a private umask are copied as root.
# Only the public help images need to be readable by the runtime user.
RUN npm run build && chmod -R a+rX dist/guide

FROM python:3.12-slim AS dependencies
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libc6-dev pkg-config libjpeg62-turbo-dev zlib1g-dev libfreetype-dev libtiff-dev \
    libwebp-dev libopenjp2-7-dev liblcms2-dev libavif-dev && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
# Each isolated page starts a new Python process on a read-only filesystem.
RUN uv sync --frozen --no-dev --no-install-project --compile-bytecode

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libavif16 libwebpmux3 libwebpdemux2 libjpeg62-turbo libtiff6 libopenjp2-7 libfreetype6 liblcms2-2 zlib1g libarchive13t64=3.7.4-4+deb13u1 tesseract-ocr=5.5.0-1* tesseract-ocr-eng=1:4.1.0-2 tesseract-ocr-fra=1:4.1.0-2 && rm -rf /var/lib/apt/lists/*
COPY --from=dependencies /app/.venv /app/.venv
COPY pyproject.toml uv.lock ./
RUN .venv/bin/python -c "from PIL import features; assert all(features.check(k) for k in ('jpg','jpg_2000','zlib','libtiff','webp','avif','freetype2','littlecms2'))"
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
COPY service service
RUN python -m compileall -q service
COPY manual manual
COPY migrations migrations
COPY alembic.ini .
COPY --from=frontend /build/dist web/dist
RUN useradd --system --uid 10001 corporate && mkdir /private-files && chown corporate /private-files
USER corporate
CMD ["sh","-c","alembic upgrade head && exec uvicorn service.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
