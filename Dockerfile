# RepoLens in one image: the web page, the backend and the code scanners.
# The keys are not in here. Everybody who runs it brings an own .env file (see the README).

# 1. Build the page. Its files are the same for every processor, so this runs on the one of the computer that builds.
FROM --platform=$BUILDPLATFORM node:22-slim AS page
WORKDIR /page
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
RUN npm run build

# 2. The scanners get their own environment, because Semgrep needs other versions of some packages.
FROM python:3.13-slim AS scanners
ARG TARGETARCH
WORKDIR /app
COPY backend/requirements-tools.txt ./
RUN python -m venv .venv-tools && .venv-tools/bin/pip install --no-cache-dir -r requirements-tools.txt
ADD https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz /gitleaks/amd64.tar.gz
ADD https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_arm64.tar.gz /gitleaks/arm64.tar.gz
RUN echo "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb  /gitleaks/amd64.tar.gz" | sha256sum --check \
 && echo "e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080  /gitleaks/arm64.tar.gz" | sha256sum --check \
 && tar -xzf /gitleaks/$TARGETARCH.tar.gz -C .venv-tools/bin gitleaks

# 3. What people download.
FROM python:3.13-slim
LABEL org.opencontainers.image.title="RepoLens" \
      org.opencontainers.image.description="Paste a public GitHub URL and understand the project." \
      org.opencontainers.image.source="https://github.com/AmanGupta1354/RepoLens"
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY --from=scanners /app/.venv-tools .venv-tools
COPY --from=page /page/dist frontend/dist
COPY config.yaml THIRD_PARTY_NOTICES.md ./
COPY backend/repolens backend/repolens
# RepoLens reads code of strangers, so it does not run as root. It may write in data/ only.
RUN useradd --create-home repolens && mkdir data && chown repolens data
USER repolens
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
VOLUME /app/data
EXPOSE 8010
HEALTHCHECK --start-period=30s CMD ["python", "-c", "import urllib.request as web; web.urlopen('http://127.0.0.1:8010/api/health', timeout=5)"]
CMD ["uvicorn", "repolens.main:create_app_with_page", "--factory", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8010"]
