FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/srv/server \
    AQLON_DB=/data/aqlon.db AQLON_BACKUP_DIR=/data/backups AQLON_HOST=0.0.0.0 AQLON_PORT=8000 TZ=Asia/Tashkent
WORKDIR /srv
COPY server/requirements.txt server/requirements.txt
RUN pip install --no-cache-dir -r server/requirements.txt
COPY server/aqlon server/aqlon
COPY server/main.py server/main.py
COPY app app
RUN useradd -r -u 1000 aqlon && mkdir -p /data && chown aqlon /data
USER aqlon
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
WORKDIR /srv/server
CMD ["python", "main.py"]
