FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    THROWAWAY_ROOT=/data \
    THROWAWAY_PREFIX="" \
    THROWAWAY_PUBLIC_BASE=http://localhost:8111 \
    STORE_PORT=8111

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY store.py AGENTS.md API.md README.md RELEASES.md CODING_RULES.md CONTEXT.md ./
COPY throway ./throway

RUN useradd --create-home --uid 10001 throway \
    && mkdir -p /data \
    && chown -R throway:throway /app /data

USER throway
VOLUME ["/data"]
EXPOSE 8111

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8111/api', timeout=3)"

CMD ["python3", "store.py"]
