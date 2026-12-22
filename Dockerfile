FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY web/package*.json web/
RUN npm --prefix web ci --no-audit --no-fund
COPY web/ web/
COPY src/ src/
RUN npm --prefix web run build:wheel

FROM python:3.12-slim AS wheel
WORKDIR /build
COPY pyproject.toml README.md LICENSE ./
COPY --from=frontend /build/src/ src/
RUN python -m pip wheel --no-deps --wheel-dir /wheel .

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --from=wheel /wheel/ /wheel/
RUN python -m pip install --no-cache-dir /wheel/*.whl && \
    python -m pip install --no-cache-dir 'mcp>=2.3,<3' && \
    rm -rf /wheel && useradd --create-home --uid 10001 researcher
USER researcher
WORKDIR /home/researcher
ENV ICERX_RENEWABLE_CACHE_DIR=/home/researcher/.cache/icerx/renewable
EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=5s --start-period=10s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz',timeout=3).read()"]
CMD ["icerx-renewable","serve","--host","0.0.0.0","--port","8000","--mcp-enabled"]
