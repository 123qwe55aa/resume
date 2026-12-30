FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home resume && mkdir /data && chown resume:resume /data
COPY app/ ./app/
COPY migrations/ ./migrations/
COPY stl/ ./stl/
COPY blog/ ./blog/
COPY icon-hop/ ./icon-hop/
COPY scrap-heart/ ./scrap-heart/
COPY index-trade.html ./
USER resume
ENV DATABASE_PATH=/data/site.sqlite3 COOKIE_SECURE=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
