FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends binutils build-essential libglib2.0-0 libnss3 libdbus-1-3 libfontconfig1 libfreetype6 libx11-6 libx11-xcb1 libxcomposite1 libxdamage1 libxrandr2 libxtst6 libxkbfile1 libpulse0 libxfixes3 libxss1 libgbm1 libdrm2 libxext6 libxrender1 libxcb1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-shm0 libxcb-sync1 libxcb-xfixes0 libxcb-xinerama0 libxcb-xkb1 libxkbcommon0 libxkbcommon-x11-0 libegl1 libgl1 libasound2 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/app/.venv
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --extra linux-desktop
COPY main.py ./
COPY ethorg ./ethorg
COPY db/schema.sql ./db/schema.sql
COPY db/migrations/002_importer.sql ./db/migrations/002_importer.sql
COPY packaging ./packaging
COPY scripts ./scripts
RUN uv run --frozen python scripts/build_distribution.py
FROM scratch AS artifacts
COPY --from=0 /app/dist/installers/ /
